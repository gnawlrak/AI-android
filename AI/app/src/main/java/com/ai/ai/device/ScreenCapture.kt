package com.ai.ai.device

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Point
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.util.Log
import android.view.WindowManager
import java.nio.ByteBuffer

/**
 * 使用 MediaProjection 截屏的单例工具类。
 * 兼容性：若 MediaProjection 未授权或初始化失败，takeScreenshot 返回 null。
 */
object ScreenCapture {

    private const val TAG = "ScreenCapture"

    // 请求权限时的 requestCode，供 Activity 在 onActivityResult 中识别
    const val REQUEST_CODE = 1002

    @Volatile
    private var appContext: Context? = null

    @Volatile
    private var projection: MediaProjection? = null

    @Volatile
    private var imageReader: ImageReader? = null

    @Volatile
    private var virtualDisplay: VirtualDisplay? = null

    private var width: Int = 0
    private var height: Int = 0
    private var density: Int = 0

    // 请求截屏权限，弹出系统授权对话框
    fun requestPermission(activity: Activity) {
        appContext = activity.applicationContext
        try {
            val mgr = activity.getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
            activity.startActivityForResult(mgr.createScreenCaptureIntent(), REQUEST_CODE)
        } catch (e: Exception) {
            Log.e(TAG, "请求截屏权限失败", e)
        }
    }

    // Activity 在 onActivityResult 中调用，将权限结果交给本类初始化
    fun onPermissionResult(context: Context, resultCode: Int, data: Intent) {
        try {
            appContext = context.applicationContext
            val mgr = context.getSystemService(Context.MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
            val proj = mgr.getMediaProjection(resultCode, data) ?: run {
                Log.w(TAG, "未获取到 MediaProjection")
                return
            }
            init(proj)
        } catch (e: Exception) {
            Log.e(TAG, "处理截屏权限结果失败", e)
        }
    }

    // 初始化 ImageReader + VirtualDisplay
    fun init(projection: MediaProjection) {
        val ctx = appContext ?: run {
            Log.w(TAG, "尚未设置 appContext，请先调用 requestPermission 或 onPermissionResult")
            return
        }
        try {
            stop()
            ScreenCapture.projection = projection

            val wm = ctx.getSystemService(Context.WINDOW_SERVICE) as WindowManager
            // 从 WindowManager 拿真实屏幕尺寸
            val realSize = Point()
            @Suppress("DEPRECATION")
            wm.defaultDisplay.getRealSize(realSize)
            width = realSize.x.coerceAtLeast(1)
            height = realSize.y.coerceAtLeast(1)
            density = ctx.resources.displayMetrics.densityDpi

            imageReader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 2)
            virtualDisplay = projection.createVirtualDisplay(
                "AIScreenCapture",
                width,
                height,
                density,
                DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                imageReader?.surface,
                null,
                null
            )
            Log.i(TAG, "ScreenCapture 已初始化 ${width}x${height}")
        } catch (e: Exception) {
            Log.e(TAG, "init 失败", e)
            stop()
        }
    }

    // 从 ImageReader 拿最新帧并转为 Bitmap；未初始化或失败返回 null
    fun takeScreenshot(): Bitmap? {
        val reader = imageReader ?: return null
        return try {
            val image = reader.acquireLatestImage() ?: return null
            try {
                imageToBitmap(image)
            } finally {
                image.close()
            }
        } catch (e: Exception) {
            Log.e(TAG, "takeScreenshot 失败", e)
            null
        }
    }

    // 将 RGBA_8888 Image 转 Bitmap，处理 rowStride padding
    private fun imageToBitmap(image: Image): Bitmap? {
        val plane = image.planes.firstOrNull() ?: return null
        val buffer: ByteBuffer = plane.buffer
        val pixelStride = plane.pixelStride
        val rowStride = plane.rowStride
        val rowPadding = rowStride - pixelStride * width
        return try {
            val bmpWidth = width + rowPadding / pixelStride
            val bmp = Bitmap.createBitmap(bmpWidth, height, Bitmap.Config.ARGB_8888)
            buffer.rewind()
            bmp.copyPixelsFromBuffer(buffer)
            if (rowPadding == 0) bmp else Bitmap.createBitmap(bmp, 0, 0, width, height)
        } catch (e: Exception) {
            Log.e(TAG, "imageToBitmap 失败", e)
            null
        }
    }

    // 释放资源
    fun stop() {
        try { virtualDisplay?.release() } catch (_: Exception) {}
        virtualDisplay = null
        try { imageReader?.close() } catch (_: Exception) {}
        imageReader = null
        try { projection?.stop() } catch (_: Exception) {}
        projection = null
    }
}
