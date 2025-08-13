package com.ai.ai

import android.content.Context
import android.content.Intent
import android.graphics.PixelFormat
import android.os.Build
import android.view.Gravity
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.view.animation.LinearInterpolator
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.Button
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.ai.ai.chat.ChatAdapter
import com.ai.ai.chat.ChatRepository

class AssistantWindowManager(private val context: Context) {

    companion object {
        const val EXTRA_MODE = "mode"
        const val MODE_VOICE = "voice"
        const val MODE_KEYBOARD = "keyboard"
    }

    private val windowManager = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
    private var containerView: View? = null
    private var params: WindowManager.LayoutParams? = null
    private var isExpanded: Boolean = false

    private val adapter = ChatAdapter()
    private val repoListener: (List<com.ai.ai.chat.Message>) -> Unit = { list ->
        adapter.submit(list)
        containerView?.findViewById<RecyclerView>(R.id.rvChat)?.scrollToPosition(adapter.itemCount - 1)
    }

    fun showFloatingWindow(startFromFullScreen: Boolean = false) {
        if (containerView != null) return
        val inflater = LayoutInflater.from(context)
        val view = inflater.inflate(R.layout.view_assistant_floating, null)
        view.layoutParams = FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT)

        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else WindowManager.LayoutParams.TYPE_PHONE
        val screenH = context.resources.displayMetrics.heightPixels
        val collapsedHeight = (screenH * 0.2f).toInt()
        val initialHeight = if (startFromFullScreen) WindowManager.LayoutParams.MATCH_PARENT else collapsedHeight
        val p = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            initialHeight,
            type,
            // 可获取输入焦点，支持软键盘
            0,
            PixelFormat.TRANSLUCENT
        )
        p.softInputMode = WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE
        p.gravity = if (startFromFullScreen) Gravity.TOP else Gravity.BOTTOM
        windowManager.addView(view, p)
        containerView = view
        params = p

        // 入场动画/初始化
        if (startFromFullScreen) { animateHeightTo(p, collapsedHeight, 200) } else {
            view.translationY = collapsedHeight.toFloat(); view.alpha = 0f
            view.animate().translationY(0f).alpha(1f).setDuration(180).setInterpolator(LinearInterpolator()).start()
        }

        // 聊天面板初始化
        val rv = view.findViewById<RecyclerView>(R.id.rvChat)
        rv.layoutManager = LinearLayoutManager(context)
        rv.adapter = adapter
        ChatRepository.addListener(repoListener)
        view.findViewById<Button>(R.id.btnSend).setOnClickListener {
            val et = view.findViewById<EditText>(R.id.etInput)
            val text = et.text?.toString().orEmpty()
            ChatRepository.sendUser(text)
            et.setText("")
        }

        bindInteractions(view)
    }

    fun hideFloatingWindow() {
        val view = containerView ?: return
        ChatRepository.removeListener(repoListener)
        val p = params
        val slide = (p?.height ?: (context.resources.displayMetrics.heightPixels * 0.2f).toInt()).toFloat()
        view.animate().translationY(slide).alpha(0f).setDuration(160).setInterpolator(LinearInterpolator()).withEndAction {
            try { windowManager.removeView(view) } catch (_: Exception) {}
            containerView = null; params = null; isExpanded = false
        }.start()
    }

    private fun bindInteractions(view: View) {
        val btnExpand = view.findViewById<View>(R.id.btnExpand)
        val btnClose = view.findViewById<View>(R.id.btnClose)
        val dragHandle = view.findViewById<View>(R.id.dragHandle)
        val barHeader = view.findViewById<View>(R.id.barHeader)

        btnExpand.setOnClickListener { openAppAndHide() }
        btnClose.setOnClickListener { hideFloatingWindow() }

        var lastYHeader = 0f
        barHeader.setOnTouchListener { _, event ->
            val p = params ?: return@setOnTouchListener false
            val screenH = context.resources.displayMetrics.heightPixels
            when (event.action) {
                MotionEvent.ACTION_DOWN -> { lastYHeader = event.rawY; true }
                MotionEvent.ACTION_MOVE -> { val dy = (event.rawY - lastYHeader).toInt(); lastYHeader = event.rawY; p.y = (p.y + dy).coerceIn(-screenH/2, screenH/2); windowManager.updateViewLayout(containerView, p); true }
                else -> false
            }
        }

        var startY = 0f
        var startH = 0
        dragHandle.setOnTouchListener { _, event ->
            val p = params ?: return@setOnTouchListener false
            val screenH = context.resources.displayMetrics.heightPixels
            val minH = (screenH * 0.15f).toInt()
            val upThresholdPx = (80 * context.resources.displayMetrics.density).toInt()
            when (event.action) {
                MotionEvent.ACTION_DOWN -> { startY = event.rawY; startH = p.height; true }
                MotionEvent.ACTION_MOVE -> { val delta = (startY - event.rawY).toInt(); val newH = (startH + delta).coerceIn(minH, screenH); p.height = newH; p.gravity = Gravity.BOTTOM; windowManager.updateViewLayout(containerView, p); true }
                MotionEvent.ACTION_UP -> { val total = (startY - event.rawY).toInt(); if (total > upThresholdPx || p.height > (screenH*0.6f)) { openAppAndHide() } else { if (p.height < (screenH*0.2f)) animateHeightTo(p, minH, 140) }; true }
                else -> false
            }
        }
    }

    private fun animateHeightTo(p: WindowManager.LayoutParams, target: Int, durationMs: Long, onEnd: (() -> Unit)? = null) {
        val start = p.height
        val total = target - start
        val v = containerView ?: return
        val frame = 8L
        val steps = (durationMs / frame).toInt().coerceAtLeast(1)
        var i = 0
        val linear = LinearInterpolator()
        v.post(object : Runnable {
            override fun run() {
                if (i >= steps) { p.height = target; p.gravity = if (target >= context.resources.displayMetrics.heightPixels) Gravity.TOP else Gravity.BOTTOM; windowManager.updateViewLayout(v, p); onEnd?.invoke(); return }
                val frac = linear.getInterpolation((i + 1).toFloat() / steps)
                p.height = (start + total * frac).toInt()
                windowManager.updateViewLayout(v, p)
                i++
                v.postDelayed(this, frame)
            }
        })
    }

    private fun openAppAndHide(mode: String? = null) {
        val p = params
        val screenH = context.resources.displayMetrics.heightPixels
        if (p != null && p.height < screenH) {
            animateHeightTo(p, WindowManager.LayoutParams.MATCH_PARENT, durationMs = 180) {
                startMainAndHide(mode)
            }
        } else {
            startMainAndHide(mode)
        }
    }

    private fun startMainAndHide(mode: String? = null) {
        val intent = Intent(context, MainActivity::class.java)
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
        if (mode != null) intent.putExtra(EXTRA_MODE, mode)
        context.startActivity(intent)
        hideFloatingWindow()
    }
}