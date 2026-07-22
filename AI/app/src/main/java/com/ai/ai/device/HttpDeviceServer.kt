package com.ai.ai.device

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.util.Base64
import com.ai.ai.accessibility.AssistantAccessibilityService
import org.json.JSONArray
import org.json.JSONObject
import org.nanohttpd.NanoHTTPD
import java.io.ByteArrayOutputStream
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException

/**
 * DroidClaw 风格的 HTTP 设备控制服务，运行在端口 8765。
 * 让 Linux 端 Agent 能通过 HTTP API 控制手机。
 */
class HttpDeviceServer(
    private val context: Context
) : NanoHTTPD(PORT) {

    companion object {
        const val PORT = 8765
    }

    // 用固定大小线程池处理并发
    private val executor: ExecutorService = Executors.newFixedThreadPool(4)

    // 自定义 AsyncRunner，使用我们的线程池
    private val asyncRunner = object : AsyncRunner {
        override fun closeAll() {
            executor.shutdownNow()
        }

        override fun exec(code: Runnable) {
            try {
                executor.execute(code)
            } catch (e: RejectedExecutionException) {
                // 线程池关闭后忽略
            }
        }
    }

    fun startServer() {
        start(SOCKET_READ_TIMEOUT, asyncRunner)
    }

    fun stopServer() {
        stop()
        executor.shutdownNow()
    }

    override fun serve(session: IHTTPSession): Response {
        val method = session.method
        val uri = session.uri ?: ""

        // 对 POST 请求解析 body
        var body = ""
        if (method == Method.POST || method == Method.PUT) {
            val files = HashMap<String, String>()
            try {
                session.parseBody(files)
                // JSON body 会被放在 "postData" 中
                body = files["postData"] ?: ""
            } catch (e: Exception) {
                return jsonResponse(
                    jsonError("解析请求体失败: ${e.message}"),
                    Response.Status.INTERNAL_ERROR
                )
            }
        }

        return try {
            when (method to uri) {
                Method.GET to "/health" -> jsonResponse("""{"status":"ok"}""")
                Method.GET to "/activity" -> {
                    val act = AssistantAccessibilityService.instance?.getCurrentActivity()
                    val obj = JSONObject()
                    obj.put("activity", act ?: JSONObject.NULL)
                    jsonResponse(obj.toString())
                }
                Method.POST to "/screenshot" -> handleScreenshot()
                Method.POST to "/tap" -> handleTap(body)
                Method.POST to "/swipe" -> handleSwipe(body)
                Method.POST to "/input" -> handleInput(body)
                Method.POST to "/press" -> handlePress(body)
                Method.POST to "/launch" -> handleLaunch(body)
                Method.POST to "/wait" -> handleWait(body)
                else -> jsonResponse(
                    """{"success":false,"error":"not found: $uri"}""",
                    Response.Status.NOT_FOUND
                )
            }
        } catch (e: Exception) {
            jsonResponse(
                jsonError("内部错误: ${e.message}"),
                Response.Status.INTERNAL_ERROR
            )
        }
    }

    // 截图 + UI 树 + 当前 Activity
    private fun handleScreenshot(): Response {
        val a11y = AssistantAccessibilityService.instance
        val bitmap = ScreenCapture.takeScreenshot()
        val imageBase64 = bitmap?.let { bitmapToBase64Png(it) } ?: ""
        val uiTreeJson = a11y?.getUiTreeJson() ?: "[]"
        val activity = a11y?.getCurrentActivity()

        val obj = JSONObject()
        obj.put("image", imageBase64)
        obj.put("ui_tree", JSONArray(uiTreeJson))
        obj.put("activity", activity ?: JSONObject.NULL)
        return jsonResponse(obj.toString())
    }

    private fun handleTap(body: String): Response {
        val json = JSONObject(body)
        val x = json.optDouble("x", 0.0).toFloat()
        val y = json.optDouble("y", 0.0).toFloat()
        val success = AssistantAccessibilityService.instance?.tap(x, y) ?: false
        return jsonResult(success)
    }

    private fun handleSwipe(body: String): Response {
        val json = JSONObject(body)
        val x1 = json.optDouble("x1", 0.0).toFloat()
        val y1 = json.optDouble("y1", 0.0).toFloat()
        val x2 = json.optDouble("x2", 0.0).toFloat()
        val y2 = json.optDouble("y2", 0.0).toFloat()
        val duration = json.optLong("duration", 300L)
        val success = AssistantAccessibilityService.instance?.swipe(x1, y1, x2, y2, duration) ?: false
        return jsonResult(success)
    }

    private fun handleInput(body: String): Response {
        val json = JSONObject(body)
        val text = json.optString("text", "")
        val success = AssistantAccessibilityService.instance?.inputText(text) ?: false
        return jsonResult(success)
    }

    private fun handlePress(body: String): Response {
        val json = JSONObject(body)
        val key = json.optString("key", "")
        val success = when (key) {
            "back" -> AssistantAccessibilityService.instance?.pressBack() ?: false
            "home" -> AssistantAccessibilityService.instance?.pressHome() ?: false
            "recent" -> AssistantAccessibilityService.instance?.pressRecent() ?: false
            else -> false
        }
        return jsonResult(success)
    }

    private fun handleLaunch(body: String): Response {
        val json = JSONObject(body)
        val pkg = json.optString("package", "")
        val act = json.optString("activity", "")
        if (pkg.isEmpty()) {
            val obj = JSONObject()
            obj.put("success", false)
            obj.put("error", "package is required")
            return jsonResponse(obj.toString())
        }
        return try {
            val intent = if (act.isNotEmpty()) {
                Intent().setClassName(pkg, act).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            } else {
                context.packageManager.getLaunchIntentForPackage(pkg)
                    ?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            if (intent != null) {
                context.startActivity(intent)
                jsonResult(true)
            } else {
                val obj = JSONObject()
                obj.put("success", false)
                obj.put("error", "no launch intent for $pkg")
                jsonResponse(obj.toString())
            }
        } catch (e: Exception) {
            val obj = JSONObject()
            obj.put("success", false)
            obj.put("error", e.message ?: "launch failed")
            jsonResponse(obj.toString())
        }
    }

    private fun handleWait(body: String): Response {
        val json = JSONObject(body)
        val ms = json.optLong("ms", 0L)
        return try {
            if (ms > 0) Thread.sleep(ms)
            jsonResult(true)
        } catch (e: Exception) {
            jsonResult(false)
        }
    }

    // 统一 {"success":true/false} 响应
    private fun jsonResult(success: Boolean): Response {
        val obj = JSONObject()
        obj.put("success", success)
        return jsonResponse(obj.toString())
    }

    private fun jsonError(message: String): String {
        val obj = JSONObject()
        obj.put("success", false)
        obj.put("error", message)
        return obj.toString()
    }

    // 构造 JSON 响应，统一 Content-Type: application/json
    private fun jsonResponse(json: String, status: Response.IStatus = Response.Status.OK): Response {
        val resp = newFixedLengthResponse(status, "application/json", json)
        return resp
    }

    // Bitmap → PNG → Base64（NO_WRAP）
    private fun bitmapToBase64Png(bitmap: Bitmap): String {
        val baos = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.PNG, 100, baos)
        return Base64.encodeToString(baos.toByteArray(), Base64.NO_WRAP)
    }
}
