package com.ai.ai.accessibility

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Path
import android.graphics.Rect
import android.util.Log
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONArray
import org.json.JSONObject

/**
 * AI 助手无障碍服务，提供设备操作能力（点击/滑动/输入/按键等）供 HttpDeviceServer 调用。
 */
class AssistantAccessibilityService : AccessibilityService() {

    companion object {
        private const val TAG = "A11yService"

        // 静态实例引用，供 HttpDeviceServer 调用
        @Volatile
        var instance: AssistantAccessibilityService? = null
    }

    // 最近一次窗口状态变化时记录的包名/类名，用于推断当前 Activity
    private var lastPackageName: String? = null
    private var lastClassName: String? = null

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        Log.i(TAG, "无障碍服务已连接")
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // 只处理事件，不做复杂逻辑
        event ?: return
        try {
            // TYPE_WINDOW_STATE_CHANGED 通常对应 Activity 切换，记录包名/类名用于推断
            if (event.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
                event.packageName?.toString()?.let { lastPackageName = it }
                event.className?.toString()?.let { lastClassName = it }
            }
        } catch (e: Exception) {
            Log.w(TAG, "处理无障碍事件失败", e)
        }
    }

    override fun onInterrupt() {
        Log.w(TAG, "无障碍服务被中断")
    }

    override fun onUnbind(intent: Intent?): Boolean {
        instance = null
        Log.i(TAG, "无障碍服务已断开")
        return super.onUnbind(intent)
    }

    // 点击：dispatchGesture，path 从 (x,y) 到 (x,y)，duration 50ms
    fun tap(x: Float, y: Float): Boolean {
        return try {
            val path = Path().apply {
                moveTo(x, y)
                lineTo(x, y)
            }
            val stroke = GestureDescription.StrokeDescription(path, 0, 50)
            val gesture = GestureDescription.Builder().addStroke(stroke).build()
            dispatchGesture(gesture, null, null)
        } catch (e: Exception) {
            Log.e(TAG, "tap 失败", e)
            false
        }
    }

    // 滑动：dispatchGesture 滑动
    fun swipe(x1: Float, y1: Float, x2: Float, y2: Float, duration: Long): Boolean {
        return try {
            val path = Path().apply {
                moveTo(x1, y1)
                lineTo(x2, y2)
            }
            val stroke = GestureDescription.StrokeDescription(path, 0, duration)
            val gesture = GestureDescription.Builder().addStroke(stroke).build()
            dispatchGesture(gesture, null, null)
        } catch (e: Exception) {
            Log.e(TAG, "swipe 失败", e)
            false
        }
    }

    // 长按：dispatchGesture duration 1500ms
    fun longPress(x: Float, y: Float): Boolean {
        return try {
            val path = Path().apply {
                moveTo(x, y)
                lineTo(x, y)
            }
            val stroke = GestureDescription.StrokeDescription(path, 0, 1500)
            val gesture = GestureDescription.Builder().addStroke(stroke).build()
            dispatchGesture(gesture, null, null)
        } catch (e: Exception) {
            Log.e(TAG, "longPress 失败", e)
            false
        }
    }

    // 输入文本：先找 focused 节点，设置剪贴板，再执行 ACTION_PASTE
    fun inputText(text: String): Boolean {
        return try {
            val root = rootInActiveWindow ?: return false
            val focused = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) ?: return false
            val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            clipboard.setPrimaryClip(ClipData.newPlainText("text", text))
            focused.performAction(AccessibilityNodeInfo.ACTION_PASTE)
        } catch (e: Exception) {
            Log.e(TAG, "inputText 失败", e)
            false
        }
    }

    // 返回键
    fun pressBack(): Boolean {
        return performGlobalAction(GLOBAL_ACTION_BACK)
    }

    // Home 键
    fun pressHome(): Boolean {
        return performGlobalAction(GLOBAL_ACTION_HOME)
    }

    // 最近任务键
    fun pressRecent(): Boolean {
        return performGlobalAction(GLOBAL_ACTION_RECENTS)
    }

    // 获取 UI 树 JSON
    fun getUiTreeJson(): String {
        val root = rootInActiveWindow ?: return "[]"
        val density = resources.displayMetrics.density
        val jsonArray = JSONArray()
        val counter = intArrayOf(0)
        traverseNode(root, jsonArray, density, counter)
        return jsonArray.toString()
    }

    // 递归遍历节点，构建简化 JSON
    private fun traverseNode(
        node: AccessibilityNodeInfo?,
        jsonArray: JSONArray,
        density: Float,
        counter: IntArray
    ) {
        node ?: return
        try {
            // 过滤掉 visible_to_user=false 的节点
            if (!node.isVisibleToUser) {
                return
            }
            val text = node.text?.toString() ?: ""
            val desc = node.contentDescription?.toString() ?: ""
            val clickable = node.isClickable
            // 只保留有 text/content_desc 或 clickable=true 的节点
            if (text.isNotEmpty() || desc.isNotEmpty() || clickable) {
                val bounds = Rect()
                node.getBoundsInScreen(bounds)
                val obj = JSONObject()
                obj.put("id", counter[0]++)
                obj.put("text", text)
                obj.put("desc", desc)
                obj.put("class", simplifyClassName(node.className?.toString() ?: ""))
                obj.put("bounds", JSONArray().apply {
                    put((bounds.left * density).toInt())
                    put((bounds.top * density).toInt())
                    put((bounds.right * density).toInt())
                    put((bounds.bottom * density).toInt())
                })
                obj.put("clickable", clickable)
                jsonArray.put(obj)
            }
            // 递归遍历子节点
            for (i in 0 until node.childCount) {
                traverseNode(node.getChild(i), jsonArray, density, counter)
            }
        } catch (e: Exception) {
            Log.e(TAG, "traverseNode 失败", e)
        }
    }

    // 类名简化：android.widget.Button → Button（取最后的类名部分）
    private fun simplifyClassName(className: String): String {
        if (className.isEmpty()) return ""
        val lastDot = className.lastIndexOf('.')
        return if (lastDot >= 0 && lastDot < className.length - 1) {
            className.substring(lastDot + 1)
        } else {
            className
        }
    }

    // 获取当前 Activity：从 rootInActiveWindow 的 packageName + window 包名推断
    fun getCurrentActivity(): String? {
        return try {
            val rootPkg = rootInActiveWindow?.packageName?.toString()
            val pkg = lastPackageName ?: rootPkg
            // 优先用窗口状态变化事件缓存的类名；其次尝试在 windows 中找活动窗口
            val cls = lastClassName ?: findActiveWindowClassName(rootPkg)
            when {
                !pkg.isNullOrEmpty() && !cls.isNullOrEmpty() && cls != pkg -> "$pkg/$cls"
                !pkg.isNullOrEmpty() -> pkg
                else -> null
            }
        } catch (e: Exception) {
            Log.e(TAG, "getCurrentActivity 失败", e)
            null
        }
    }

    // 尝试在 windows 列表中找活动应用窗口的包名作为兜底
    private fun findActiveWindowClassName(fallbackPkg: String?): String? {
        return try {
            val windows = windows ?: return null
            for (window in windows) {
                if (window.isActive && window.type == AccessibilityWindowInfo.TYPE_APPLICATION) {
                    val root = window.root ?: continue
                    val wp = root.packageName?.toString()
                    if (!wp.isNullOrEmpty()) return wp
                }
            }
            fallbackPkg
        } catch (e: Exception) {
            fallbackPkg
        }
    }
}
