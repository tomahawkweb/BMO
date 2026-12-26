package com.bmo.companion.character

enum class BmoState(val riveValue: Float) {
    Idle(0f),
    Listening(1f),
    Thinking(2f),
    Speaking(3f),
    Happy(4f),
    Confused(5f),
    Sad(6f),
    Sleeping(7f),
    Waking(8f),
    Error(9f),
}

enum class BmoCue {
    None,
    JokeThink,
    JokeAfter,
}

object CompanionEvents {
    const val CONVERSATION_STARTED = "conversation.started"
    const val VOICE_LISTENING = "voice.listening"
    const val VOICE_PROCESSING = "voice.processing"
    const val VOICE_SPEAKING = "voice.speaking"
    const val VOICE_INTERRUPTED = "voice.interrupted"
    const val CONVERSATION_FINISHED = "conversation.finished"
    const val EMOTION_HAPPY = "emotion.happy"
    const val EMOTION_CONFUSED = "emotion.confused"
    const val EMOTION_SAD = "emotion.sad"
    const val SYSTEM_ERROR = "system.error"
    const val SYSTEM_SLEEP = "system.sleep"
    const val SYSTEM_WAKE = "system.wake"

    fun stateFor(event: String): BmoState? = when (event) {
        CONVERSATION_STARTED, SYSTEM_WAKE -> BmoState.Waking
        VOICE_LISTENING, VOICE_INTERRUPTED -> BmoState.Listening
        VOICE_PROCESSING -> BmoState.Thinking
        VOICE_SPEAKING -> BmoState.Speaking
        CONVERSATION_FINISHED -> BmoState.Idle
        EMOTION_HAPPY -> BmoState.Happy
        EMOTION_CONFUSED -> BmoState.Confused
        EMOTION_SAD -> BmoState.Sad
        SYSTEM_ERROR -> BmoState.Error
        SYSTEM_SLEEP -> BmoState.Sleeping
        else -> null
    }
}
