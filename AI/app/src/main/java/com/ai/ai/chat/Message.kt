package com.ai.ai.chat

enum class Sender { USER, BOT }

data class Message(
    val id: Long,
    val text: String,
    val sender: Sender
)
