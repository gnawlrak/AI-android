package com.ai.ai

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.TextUtils
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.ai.ai.accessibility.AssistantAccessibilityService
import com.ai.ai.chat.ChatAdapter
import com.ai.ai.chat.ChatRepository

class MainActivity : AppCompatActivity() {

    private lateinit var windowManager: AssistantWindowManager
    private var floatingVisible: Boolean = false

    private val adapter = ChatAdapter()
    private val repoListener: (List<com.ai.ai.chat.Message>) -> Unit = {
        adapter.submit(it)
        findViewById<RecyclerView>(R.id.rvChat)?.scrollToPosition(adapter.itemCount - 1)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        windowManager = AssistantWindowManager(applicationContext)

        findViewById<TextView>(R.id.tvStatus).text = "AI 助手控制台"

        findViewById<Button>(R.id.btnStartService).setOnClickListener { startAssistantService() }
        findViewById<Button>(R.id.btnStopService).setOnClickListener {
            stopService(Intent(this, AssistantForegroundService::class.java))
            Toast.makeText(this, "已请求停止服务", Toast.LENGTH_SHORT).show()
        }
        findViewById<Button>(R.id.btnCheckOverlay).setOnClickListener {
            ensureOverlayPermissionIfNeeded(); requestRuntimePermissions(); checkAccessibilityPermission()
        }
        findViewById<Button>(R.id.btnToggleFloat).setOnClickListener {
            if (floatingVisible) { windowManager.hideFloatingWindow(); floatingVisible = false }
            else { ensureOverlayPermissionIfNeeded(); windowManager.showFloatingWindow(); floatingVisible = true; Handler(Looper.getMainLooper()).postDelayed({ moveTaskToBack(true) }, 200) }
        }

        // 初始化聊天面板
        val rv = findViewById<RecyclerView>(R.id.rvChat)
        rv.layoutManager = LinearLayoutManager(this)
        rv.adapter = adapter
        ChatRepository.addListener(repoListener)
        findViewById<Button>(R.id.btnSend).setOnClickListener {
            val et = findViewById<EditText>(R.id.etInput)
            val text = et.text?.toString().orEmpty()
            ChatRepository.sendUser(text)
            et.setText("")
        }

        intent.getStringExtra(AssistantWindowManager.EXTRA_MODE)?.let { mode ->
            when (mode) {
                AssistantWindowManager.MODE_VOICE -> Toast.makeText(this, "进入语音模式", Toast.LENGTH_SHORT).show()
                AssistantWindowManager.MODE_KEYBOARD -> Toast.makeText(this, "进入键盘模式", Toast.LENGTH_SHORT).show()
            }
        }

        ensureOverlayPermissionIfNeeded(); requestRuntimePermissions(); startAssistantService()
    }

    override fun onDestroy() {
        super.onDestroy()
        ChatRepository.removeListener(repoListener)
    }

    private fun requestRuntimePermissions() {
        val permissions = mutableListOf(Manifest.permission.RECORD_AUDIO)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) { permissions += Manifest.permission.POST_NOTIFICATIONS }
        if (permissions.isNotEmpty()) { ActivityCompat.requestPermissions(this, permissions.toTypedArray(), 1001) }
    }

    private fun ensureOverlayPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M && !Settings.canDrawOverlays(this)) {
            Toast.makeText(this, "请授予悬浮窗权限以显示小窗", Toast.LENGTH_LONG).show()
            val intent = Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName"))
            startActivity(intent)
        }
    }

    private fun startAssistantService() {
        val intent = Intent(this, AssistantForegroundService::class.java)
        ContextCompat.startForegroundService(this, intent)
        Toast.makeText(this, "已请求启动服务", Toast.LENGTH_SHORT).show()
    }

    // 检查无障碍服务是否开启；未开启则弹 Toast 引导用户去无障碍设置页
    private fun checkAccessibilityPermission(): Boolean {
        val enabled = isAccessibilityServiceEnabled()
        if (!enabled) {
            Toast.makeText(this, "请开启 AI 助手无障碍服务以支持自动操作", Toast.LENGTH_LONG).show()
            try {
                startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
            } catch (e: Exception) {
                Toast.makeText(this, "无法打开无障碍设置页", Toast.LENGTH_SHORT).show()
            }
        }
        return enabled
    }

    // 查询系统设置，确认我们的无障碍服务是否已被启用
    private fun isAccessibilityServiceEnabled(): Boolean {
        val expected = "${packageName}/${AssistantAccessibilityService::class.java.name}"
        val enabled = try {
            Settings.Secure.getInt(contentResolver, Settings.Secure.ACCESSIBILITY_ENABLED, 0) == 1
        } catch (e: Exception) {
            false
        }
        if (!enabled) return false
        val list = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES)
            ?: return false
        val splitter = TextUtils.SimpleStringSplitter(':').apply { setString(list) }
        while (splitter.hasNext()) {
            if (splitter.next().equals(expected, ignoreCase = true)) return true
        }
        return false
    }
}
