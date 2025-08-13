package com.ai.ai

import android.content.Context

class WakeManager(private val context: Context) {

    private val windowManager = AssistantWindowManager(context)

    fun onVoiceWake() {
        windowManager.showFloatingWindow()
        // TODO: 切换到语音输入模式
    }

    fun onTouchWake() {
        windowManager.showFloatingWindow()
        // TODO: 切换到文本输入模式
    }

    fun onKeyWake() {
        windowManager.showFloatingWindow()
    }

    fun collapse() {
        windowManager.hideFloatingWindow()
    }
} 