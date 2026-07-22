package com.ai.ai

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.IBinder
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.lifecycle.LifecycleService
import com.ai.ai.device.HttpDeviceServer

class AssistantForegroundService : LifecycleService() {

    private val channelId = "assistant_foreground_channel"
    private val notificationId = 10001

    private lateinit var wakeManager: WakeManager
    private var voiceEngine: VoiceEngine? = null

    // HTTP 设备控制服务（端口 8765），供 Linux 端 Agent 调用
    private var httpServer: HttpDeviceServer? = null

    override fun onCreate() {
        super.onCreate()
        wakeManager = WakeManager(applicationContext)
        startAsForeground()
        // 初始化语音引擎并开始监听
        voiceEngine = VoiceEngine(applicationContext) {
            wakeManager.onVoiceWake()
        }.also { it.startHotwordListening() }

        // 启动 HTTP 设备控制服务
        try {
            httpServer = HttpDeviceServer(applicationContext).also { it.startServer() }
            Log.i("AssistantService", "HTTP 设备控制服务已启动于端口 ${HttpDeviceServer.PORT}")
        } catch (e: Exception) {
            Log.e("AssistantService", "HTTP 设备控制服务启动失败", e)
            httpServer = null
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        return Service.START_STICKY
    }

    override fun onDestroy() {
        super.onDestroy()
        voiceEngine?.stopHotwordListening()
        voiceEngine = null
        // 停止 HTTP 设备控制服务
        try {
            httpServer?.stopServer()
        } catch (e: Exception) {
            Log.e("AssistantService", "HTTP 设备控制服务停止失败", e)
        }
        httpServer = null
    }

    override fun onBind(intent: Intent): IBinder? {
        return super.onBind(intent)
    }

    private fun startAsForeground() {
        createChannelIfNeeded()
        val pendingIntent = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val notification: Notification = NotificationCompat.Builder(this, channelId)
            .setContentTitle("AI 助手正在后台运行")
            .setContentText("语音唤醒监听已开启")
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentIntent(pendingIntent)
            .setOngoing(true)
            .build()
        startForeground(notificationId, notification)
    }

    private fun createChannelIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                channelId,
                "AI Assistant",
                NotificationManager.IMPORTANCE_LOW
            )
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            nm.createNotificationChannel(channel)
        }
    }
} 