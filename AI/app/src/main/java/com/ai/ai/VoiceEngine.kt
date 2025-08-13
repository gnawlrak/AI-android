package com.ai.ai

import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

class VoiceEngine(
    private val context: Context,
    private val onWake: () -> Unit
) {
    private val scope = CoroutineScope(Dispatchers.Default)
    private var runningJob: Job? = null

    fun startHotwordListening() {
        if (runningJob?.isActive == true) return
        runningJob = scope.launch {
            // TODO: 集成 Porcupine/Snowboy 或本地 VAD + 简易关键词匹配
            // 这里只做占位：模拟监听并回调
        }
    }

    fun stopHotwordListening() {
        runningJob?.cancel()
        runningJob = null
    }
} 