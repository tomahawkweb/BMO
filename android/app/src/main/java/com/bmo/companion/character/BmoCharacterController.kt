package com.bmo.companion.character

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class CharacterSnapshot(
    val state: BmoState = BmoState.Sleeping,
    val viseme: Int = 0,
    val speechEnergy: Float = 0f,
    val status: String = "Sleeping",
    val face: BmoCue = BmoCue.None,
    val mood: BmoState = BmoState.Idle,
    val musicPlaying: Boolean = false,
)

class BmoCharacterController(
    private val scope: CoroutineScope,
) {
    private val mutable = MutableStateFlow(CharacterSnapshot())
    val snapshot: StateFlow<CharacterSnapshot> = mutable.asStateFlow()

    private var overlayJob: Job? = null
    private var settleJob: Job? = null
    private var conversational = BmoState.Idle
    private var jokeCue = false
    private var heldFace = BmoCue.None
    private var mood = BmoState.Idle

    fun beginJoke() {
        jokeCue = true
        heldFace = BmoCue.None
    }

    fun finishJoke(): Boolean {
        if (!jokeCue) return false
        jokeCue = false
        heldFace = BmoCue.JokeAfter
        overlayJob?.cancel()
        settleJob?.cancel()
        conversational = BmoState.Idle
        setState(BmoState.Idle, "Here with you", viseme = 0, energy = 0f, face = BmoCue.JokeAfter)
        settleJob = scope.launch {
            delay(1800)
            heldFace = BmoCue.None
            setState(conversational, labelFor(conversational))
        }
        return true
    }

    fun handle(event: String, detail: String = "") {
        if (heldFace == BmoCue.None) {
            settleJob?.cancel()
        }
        when (event) {
            CompanionEvents.EMOTION_HAPPY,
            CompanionEvents.EMOTION_CONFUSED,
            CompanionEvents.EMOTION_SAD,
            CompanionEvents.EMOTION_SURPRISED,
            CompanionEvents.EMOTION_LOVE,
            CompanionEvents.EMOTION_PLAYFUL,
            CompanionEvents.EMOTION_ANGRY,
            CompanionEvents.EMOTION_SMUG,
            CompanionEvents.EMOTION_DIZZY,
            -> {
                mood = CompanionEvents.stateFor(event) ?: mood
                if (!jokeCue) holdEmotion(mood, detail)
            }
            CompanionEvents.CONVERSATION_STARTED,
            CompanionEvents.SYSTEM_WAKE,
            -> wake(detail)
            CompanionEvents.SYSTEM_SLEEP -> {
                clearJoke()
                mood = BmoState.Idle
                settleJob?.cancel()
                overlayJob?.cancel()
                conversational = BmoState.Sleeping
                setState(BmoState.Sleeping, detail.ifBlank { "Sleeping" }, viseme = 0, energy = 0f)
            }
            CompanionEvents.SYSTEM_ERROR -> {
                clearJoke()
                settleJob?.cancel()
                conversational = BmoState.Idle
                setState(BmoState.Error, detail.ifBlank { "Something went wrong" })
                settleLater(BmoState.Idle, 1800)
            }
            CompanionEvents.VOICE_INTERRUPTED -> {
                clearJoke()
                settleJob?.cancel()
                conversational = BmoState.Listening
                setState(BmoState.Listening, detail.ifBlank { "Listening" }, viseme = 0, energy = 0f)
            }
            CompanionEvents.CONVERSATION_FINISHED -> {
                if (finishJoke()) return
                mood = BmoState.Idle
                conversational = BmoState.Idle
                setState(BmoState.Idle, detail.ifBlank { "Here with you" }, viseme = 0, energy = 0f)
            }
            else -> {
                val next = CompanionEvents.stateFor(event) ?: return
                conversational = next
                if (next == BmoState.Speaking) overlayJob?.cancel()
                setState(next, detail.ifBlank { labelFor(next) })
            }
        }
    }

    fun setViseme(viseme: Int, energy: Float) {
        val current = mutable.value
        if (current.state == BmoState.Speaking) {
            mutable.value = current.copy(viseme = viseme, speechEnergy = energy)
        }
    }

    fun setMusicPlaying(playing: Boolean) {
        val current = mutable.value
        if (current.musicPlaying != playing) {
            mutable.value = current.copy(musicPlaying = playing)
        }
    }

    private fun wake(detail: String) {
        clearJoke()
        settleJob?.cancel()
        conversational = BmoState.Idle
        setState(BmoState.Waking, detail.ifBlank { "Waking up" })
        settleLater(BmoState.Idle, 900, "Here with you")
    }

    private fun clearJoke() {
        jokeCue = false
        heldFace = BmoCue.None
    }

    private fun holdEmotion(state: BmoState, detail: String) {
        overlayJob?.cancel()
        setState(state, detail.ifBlank { labelFor(state) })
    }

    private fun settleLater(state: BmoState, waitMs: Long, status: String = labelFor(state)) {
        settleJob?.cancel()
        settleJob = scope.launch {
            delay(waitMs)
            conversational = state
            setState(state, status)
        }
    }

    private fun setState(
        state: BmoState,
        status: String,
        viseme: Int = mutable.value.viseme,
        energy: Float = mutable.value.speechEnergy,
        face: BmoCue = faceFor(state),
    ) {
        mutable.value = CharacterSnapshot(
            state = state,
            viseme = if (state == BmoState.Speaking) viseme else 0,
            speechEnergy = if (state == BmoState.Speaking) energy else 0f,
            status = status,
            face = face,
            mood = mood,
            musicPlaying = mutable.value.musicPlaying,
        )
    }

    private fun faceFor(state: BmoState): BmoCue = when {
        heldFace == BmoCue.JokeAfter &&
            state != BmoState.Speaking &&
            state != BmoState.Sleeping &&
            state != BmoState.Waking -> BmoCue.JokeAfter
        jokeCue && state == BmoState.Thinking -> BmoCue.JokeThink
        else -> BmoCue.None
    }

    private fun labelFor(state: BmoState): String = when (state) {
        BmoState.Idle -> "Here with you"
        BmoState.Listening -> "Listening"
        BmoState.Thinking -> "Thinking"
        BmoState.Speaking -> "Speaking"
        BmoState.Happy -> "Happy"
        BmoState.Confused -> "Curious"
        BmoState.Sad -> "Concerned"
        BmoState.Sleeping -> "Sleeping"
        BmoState.Waking -> "Waking up"
        BmoState.Error -> "Something went wrong"
        BmoState.Surprised -> "Surprised"
        BmoState.Love -> "Fond"
        BmoState.Playful -> "Playful"
        BmoState.Angry -> "Annoyed"
        BmoState.Smug -> "Smug"
        BmoState.Dizzy -> "Dizzy"
    }
}
