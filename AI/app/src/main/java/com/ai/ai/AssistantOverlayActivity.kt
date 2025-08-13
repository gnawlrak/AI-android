package com.ai.ai

import android.os.Build
import android.os.Bundle
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.animation.LinearInterpolator
import android.widget.FrameLayout
import androidx.appcompat.app.AppCompatActivity

class AssistantOverlayActivity : AppCompatActivity() {

	private lateinit var container: FrameLayout
	private lateinit var panel: View

	override fun onCreate(savedInstanceState: Bundle?) {
		super.onCreate(savedInstanceState)

		// 透明背景 + 背景模糊（Android 12+，且加容错）
		if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
			try {
				window.setBackgroundBlurRadius(dp(28))
			} catch (_: Throwable) {
				// 设备/ROM 不支持系统背景模糊，忽略
			}
		}
		window.addFlags(WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS)

		container = FrameLayout(this)
		setContentView(container)

		panel = layoutInflater.inflate(R.layout.view_assistant_floating, container, false)
		val screenH = resources.displayMetrics.heightPixels
		val collapsedH = (screenH * 0.2f).toInt()
		val lp = FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, collapsedH)
		lp.gravity = Gravity.BOTTOM
		panel.layoutParams = lp
		container.addView(panel)

		// 入场：线性自底部上滑淡入
		panel.translationY = collapsedH.toFloat()
		panel.alpha = 0f
		panel.animate().translationY(0f).alpha(1f).setDuration(160).setInterpolator(LinearInterpolator()).start()

		bindInteractions()
	}

	private fun bindInteractions() {
		panel.findViewById<View>(R.id.btnClose).setOnClickListener { finishWithSlideOut() }
		panel.findViewById<View>(R.id.btnExpand).setOnClickListener { expandToFullThenFinishToApp(null) }

		// 标题栏拖动整体
		val bar = panel.findViewById<View>(R.id.barHeader)
		var lastY = 0f
		bar.setOnTouchListener { _, e ->
			val lp = panel.layoutParams as FrameLayout.LayoutParams
			when (e.action) {
				MotionEvent.ACTION_DOWN -> { lastY = e.rawY; true }
				MotionEvent.ACTION_MOVE -> {
					val dy = (e.rawY - lastY).toInt(); lastY = e.rawY
					lp.topMargin = (lp.topMargin + dy).coerceAtLeast(0)
					lp.bottomMargin = 0
					panel.layoutParams = lp
					true
				}
				else -> false
			}
		}

		// 横条拖动改变高度，上滑超过阈值回全屏
		val handle = panel.findViewById<View>(R.id.dragHandle)
		var startY = 0f
		var startH = 0
		handle.setOnTouchListener { _, e ->
			val screenH = resources.displayMetrics.heightPixels
			val minH = (screenH * 0.15f).toInt()
			val upThreshold = (80 * resources.displayMetrics.density).toInt()
			val lp = panel.layoutParams as FrameLayout.LayoutParams
			when (e.action) {
				MotionEvent.ACTION_DOWN -> { startY = e.rawY; startH = lp.height; true }
				MotionEvent.ACTION_MOVE -> {
					val delta = (startY - e.rawY).toInt()
					lp.height = (startH + delta).coerceIn(minH, screenH)
					panel.layoutParams = lp
					true
				}
				MotionEvent.ACTION_UP -> {
					val totalDelta = (startY - e.rawY).toInt()
					if (totalDelta > upThreshold || lp.height > (screenH * 0.6f)) {
						expandToFullThenFinishToApp(null)
					} else if (lp.height < (screenH * 0.2f)) {
						animateHeightTo(minH, 120)
					}
					true
				}
				else -> false
			}
		}
	}

	private fun expandToFullThenFinishToApp(mode: String?) {
		val screenH = resources.displayMetrics.heightPixels
		animateHeightTo(screenH, 160) {
			// 跳回主应用
			val intent = intent.setClass(this, MainActivity::class.java)
			if (mode != null) intent.putExtra(AssistantWindowManager.EXTRA_MODE, mode)
			startActivity(intent)
			finish()
		}
	}

	private fun finishWithSlideOut() {
		val h = panel.height
		panel.animate().translationY(h.toFloat()).alpha(0f).setDuration(140).setInterpolator(LinearInterpolator()).withEndAction { finish() }.start()
	}

	private fun animateHeightTo(target: Int, duration: Long, end: (() -> Unit)? = null) {
		val lp = panel.layoutParams as FrameLayout.LayoutParams
		val start = lp.height
		val total = target - start
		val frame = 8L
		val steps = (duration / frame).toInt().coerceAtLeast(1)
		var i = 0
		val linear = LinearInterpolator()
		panel.post(object : Runnable {
			override fun run() {
				if (i >= steps) { lp.height = target; panel.layoutParams = lp; end?.invoke(); return }
				val frac = linear.getInterpolation((i + 1).toFloat() / steps)
				lp.height = (start + total * frac).toInt()
				panel.layoutParams = lp
				i++
				panel.postDelayed(this, frame)
			}
		})
	}

	private fun dp(v: Int): Int = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics).toInt()
}
