package com.ai.ai.chat

object ChatRepository {
    private val listeners = mutableSetOf<(List<Message>) -> Unit>()
    private val _messages = mutableListOf<Message>()

    val messages: List<Message> get() = _messages

    fun addListener(l: (List<Message>) -> Unit) { listeners += l; l(_messages) }
    fun removeListener(l: (List<Message>) -> Unit) { listeners -= l }

    fun sendUser(text: String) {
        if (text.isBlank()) return
        _messages += Message(System.currentTimeMillis(), text.trim(), Sender.USER)
        notifyAllChanged()
        // demo: 简单回声
        _messages += Message(System.currentTimeMillis() + 1, "AI: ${text.trim()}", Sender.BOT)
        notifyAllChanged()
    }

    private fun notifyAllChanged() {
        val snapshot = _messages.toList()
        listeners.forEach { it(snapshot) }
    }
}
