package com.bmo.companion

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.bmo.companion.character.BmoCharacterController
import com.bmo.companion.character.CompanionEvents
import com.bmo.companion.data.BmoApi
import com.bmo.companion.data.DeviceLocation
import com.bmo.companion.data.ChatMessage
import com.bmo.companion.data.CompanionSettings
import com.bmo.companion.data.ConversationCues
import com.bmo.companion.data.MicEngine
import com.bmo.companion.data.MusicTrack
import com.bmo.companion.data.ServerStore
import com.bmo.companion.data.SpeechPlayer
import com.bmo.companion.data.VisemeEvent
import com.bmo.companion.data.VoiceRecorder
import com.bmo.companion.data.WakePhrases
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlin.coroutines.resume

data class CompanionUi(
    val messages: List<ChatMessage> = emptyList(),
    val liveText: String = "",
    val draft: String = "",
    val connected: Boolean = false,
    val connecting: Boolean = false,
    val listening: Boolean = false,
    val speaking: Boolean = false,
    val showSettings: Boolean = false,
    val settings: CompanionSettings = CompanionSettings(
        userName = "Daniel",
        memoryEnabled = true,
        voiceName = "",
        speakingSpeed = 1f,
        volume = 1f,
        voices = emptyList(),
        serverUrl = ServerStore.defaultServerUrl(),
    ),
    val tracks: List<MusicTrack> = emptyList(),
    val nowPlaying: String = "",
    val error: String = "",
    val wakeEnabled: Boolean = true,
    val waitingForWake: Boolean = false,
    val conversationOpen: Boolean = false,
    val sleeping: Boolean = false,
    val notice: String = "",
    val quoting: Boolean = false,
)

class CompanionViewModel(application: Application) : AndroidViewModel(application) {
    val character = BmoCharacterController(viewModelScope)
    private val store = ServerStore(application)
    private val api = BmoApi(store.load())
    private val recorder = VoiceRecorder()
    private val mic = MicEngine(application)
    private val speech = SpeechPlayer()
    private val music = SpeechPlayer()

    private val mutableUi = MutableStateFlow(
        CompanionUi(
            settings = CompanionUi().settings.copy(serverUrl = store.load()),
            wakeEnabled = store.loadWakeEnabled(),
        ),
    )
    val ui: StateFlow<CompanionUi> = mutableUi.asStateFlow()
    private val mutablePreviewFace = MutableStateFlow<String?>(null)
    val previewFace: StateFlow<String?> = mutablePreviewFace.asStateFlow()

    private var conversationId = ""
    private var visemeJob: Job? = null
    private var retryJob: Job? = null
    private var connectJob: Job? = null
    private var started = false
    private var micPermission = false
    private var micReady = false
    private var foreground = false
    private var processing = false
    private var capturingWithMic = false
    private var awaitingFollowUp = false
    private var followUpMisses = 0
    private var conversationOpen = false
    private var sleeping = false
    private var lagJob: Job? = null
    private var followUpJob: Job? = null
    private var speechToken = 0
    private var turnToken = 0
    private var quoteJob: Job? = null
    private var musicJob: Job? = null

    init {
        connect()
        mic.prepare(
            onReady = {
                micReady = true
                syncWake()
            },
            onError = { detail ->
                mutableUi.value = mutableUi.value.copy(error = detail)
            },
        )
    }

    fun connect() {
        if (connectJob?.isActive == true) return
        retryJob?.cancel()
        connectJob = viewModelScope.launch {
            if (!sleeping) {
                character.handle(CompanionEvents.SYSTEM_WAKE)
            }
            mutableUi.value = mutableUi.value.copy(connecting = true)
            try {
                withContext(Dispatchers.IO) {
                    val url = reachableServerUrl()
                    store.save(url)
                    api.updateBaseUrl(url)
                    val conversation = api.openConversation()
                    conversationId = conversation.id
                    val settings = api.settings()
                    val tracks = api.music()
                    mutableUi.value = mutableUi.value.copy(
                        messages = conversation.messages,
                        connected = true,
                        connecting = false,
                        settings = settings.copy(serverUrl = url),
                        tracks = tracks,
                        error = "",
                    )
                }
                if (sleeping) {
                    character.handle(CompanionEvents.SYSTEM_SLEEP, "Sleeping")
                } else {
                    character.handle(CompanionEvents.CONVERSATION_STARTED)
                }
                started = true
                startMusicWatch()
                syncWake()
            } catch (error: Exception) {
                mutableUi.value = mutableUi.value.copy(
                    connected = false,
                    connecting = false,
                    error = error.message ?: "BMO could not wake up.",
                )
                character.handle(CompanionEvents.SYSTEM_ERROR, error.message ?: "")
                scheduleRetry()
            }
        }
    }

    fun onDraft(value: String) {
        mutableUi.value = mutableUi.value.copy(draft = value)
    }

    fun sendDraft() {
        val text = mutableUi.value.draft.trim()
        if (text.isEmpty()) return
        val localCue = ConversationCues.wantsSleep(text) ||
            ConversationCues.wantsWake(text) ||
            WakePhrases.heardWake(text, includeWakeUp = true)
        if (conversationId.isBlank() && !localCue) {
            mutableUi.value = mutableUi.value.copy(error = "Waiting for the local service.")
            connect()
            return
        }
        mutableUi.value = mutableUi.value.copy(draft = "")
        handleUserTurn(text)
    }

    fun onMicPermission(granted: Boolean) {
        micPermission = granted
        if (!granted && mutableUi.value.wakeEnabled) {
            mutableUi.value = mutableUi.value.copy(
                error = "Microphone permission is needed to hear Hey BMO.",
            )
        }
        syncWake()
    }

    fun startTalk() {
        if (mutableUi.value.quoting) {
            stopQuotes()
            return
        }
        if (mutableUi.value.speaking) {
            interrupt()
        }
        if (mutableUi.value.listening) {
            finishTalk()
            return
        }
        followUpJob?.cancel()
        mic.stop()
        capturingWithMic = false
        awaitingFollowUp = false
        if (sleeping) {
            wakeFromSleep()
        }
        mutableUi.value = mutableUi.value.copy(
            listening = true,
            waitingForWake = false,
            notice = "I'm listening",
            error = "",
        )
        character.handle(CompanionEvents.VOICE_LISTENING, "I'm listening")
        viewModelScope.launch {
            holdMusicForListen()
            recorder.start()
        }
    }

    fun reciteQuotes() {
        if (quoteJob?.isActive == true) return
        quoteJob = viewModelScope.launch {
            while (!mutableUi.value.connected) {
                delay(200)
            }
            followUpJob?.cancel()
            lagJob?.cancel()
            mic.stop()
            capturingWithMic = false
            conversationOpen = false
            processing = true
            mutableUi.value = mutableUi.value.copy(
                quoting = true,
                listening = false,
                waitingForWake = false,
                conversationOpen = false,
                error = "",
                notice = "Checking quotes",
            )
            try {
                val quotes = withContext(Dispatchers.IO) { api.quotes() }
                if (quotes.isEmpty()) {
                    throw IllegalStateException("BMO has no quotes to say.")
                }
                quotes.forEachIndexed { index, quote ->
                    if (!mutableUi.value.quoting) return@launch
                    val label = "Quote ${index + 1} of ${quotes.size}"
                    mutableUi.value = mutableUi.value.copy(notice = quote.text)
                    character.handle(CompanionEvents.VOICE_PROCESSING, label)
                    speakAndWait(quote.text, label)
                    delay(700)
                }
                mutableUi.value = mutableUi.value.copy(
                    quoting = false,
                    notice = "Here with you",
                    speaking = false,
                )
                character.handle(CompanionEvents.CONVERSATION_FINISHED, "Here with you")
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                mutableUi.value = mutableUi.value.copy(
                    quoting = false,
                    speaking = false,
                    error = error.message ?: "BMO could not say the quotes.",
                    notice = "",
                )
                character.handle(CompanionEvents.SYSTEM_ERROR, error.message ?: "")
            } finally {
                processing = false
                if (!mutableUi.value.quoting) {
                    syncWake()
                }
            }
        }
    }

    fun reciteChristmas() {
        if (quoteJob?.isActive == true) return
        quoteJob = viewModelScope.launch {
            while (!mutableUi.value.connected) {
                delay(200)
            }
            followUpJob?.cancel()
            lagJob?.cancel()
            mic.stop()
            capturingWithMic = false
            conversationOpen = false
            processing = true
            mutableUi.value = mutableUi.value.copy(
                quoting = true,
                listening = false,
                waitingForWake = false,
                conversationOpen = false,
                error = "",
                notice = "Christmas greeting",
            )
            try {
                character.handle(CompanionEvents.EMOTION_HAPPY, "Happy")
                delay(700)
                speakAndWait("Hello team!", "Christmas greeting")
                delay(450)
                character.handle(CompanionEvents.EMOTION_LOVE, "Fond")
                delay(700)
                speakAndWait(
                    "Daniel wanted to wish you all a Merry Christmas. I am BMO, his personal assistant. I cannot wait to see you all soon.",
                    "Christmas greeting",
                )
                delay(500)
                character.handle(CompanionEvents.CONVERSATION_FINISHED, "Here with you")
                character.beginJoke()
                character.handle(CompanionEvents.VOICE_PROCESSING, "Joke")
                delay(900)
                character.handle(CompanionEvents.EMOTION_PLAYFUL, "Playful")
                speakAndWait("Let me tell you a joke.", "Joke")
                delay(350)
                speakAndWait(
                    "Why can't Santa's crew share? Too many elfish habits.",
                    "Joke",
                )
                character.handle(CompanionEvents.CONVERSATION_FINISHED, "Here with you")
                delay(1800)
                character.handle(CompanionEvents.EMOTION_HAPPY, "Happy")
                delay(700)
                speakAndWait("See you next year!", "Christmas greeting")
                delay(700)
                mutableUi.value = mutableUi.value.copy(
                    quoting = false,
                    notice = "Here with you",
                    speaking = false,
                )
                character.handle(CompanionEvents.CONVERSATION_FINISHED, "Here with you")
            } catch (error: CancellationException) {
                throw error
            } catch (error: Exception) {
                mutableUi.value = mutableUi.value.copy(
                    quoting = false,
                    speaking = false,
                    error = error.message ?: "BMO could not say the Christmas greeting.",
                    notice = "",
                )
                character.handle(CompanionEvents.SYSTEM_ERROR, error.message ?: "")
            } finally {
                processing = false
                if (!mutableUi.value.quoting) {
                    syncWake()
                }
            }
        }
    }

    fun askFromDebug(text: String) {
        val spoken = text.trim()
        if (spoken.isBlank()) return
        viewModelScope.launch {
            while (!mutableUi.value.connected || conversationId.isBlank()) {
                delay(200)
            }
            sendText(spoken, speakReply = true)
        }
    }

    fun previewFace(name: String?) {
        mutablePreviewFace.value = name?.takeIf { it.isNotBlank() }
    }

    fun previewEvent(event: String) {
        when (event) {
            "joke.think" -> {
                character.beginJoke()
                character.handle(CompanionEvents.VOICE_PROCESSING, "Joke")
            }
            "joke.after" -> {
                character.beginJoke()
                character.handle(CompanionEvents.CONVERSATION_FINISHED, "Here with you")
            }
            else -> character.handle(event, event)
        }
    }

    fun stopQuotes() {
        quoteJob?.cancel()
        quoteJob = null
        speechToken += 1
        visemeJob?.cancel()
        lagJob?.cancel()
        speech.stop()
        processing = false
        mutableUi.value = mutableUi.value.copy(
            quoting = false,
            speaking = false,
            notice = "Here with you",
            error = "",
        )
        character.handle(CompanionEvents.CONVERSATION_FINISHED, "Here with you")
        syncWake()
    }

    fun interrupt() {
        if (mutableUi.value.quoting) {
            stopQuotes()
            return
        }
        speechToken += 1
        visemeJob?.cancel()
        lagJob?.cancel()
        speech.stop()
        mutableUi.value = mutableUi.value.copy(
            speaking = false,
            notice = if (sleeping) "Say wake up or Hey BMO" else "",
        )
        if (sleeping) {
            character.handle(CompanionEvents.SYSTEM_SLEEP, "Sleeping")
        } else {
            character.handle(CompanionEvents.VOICE_INTERRUPTED)
        }
        resumeAfterTurn()
    }

    fun toggleSettings() {
        val opening = !mutableUi.value.showSettings
        if (opening) {
            if (mutableUi.value.quoting) {
                stopQuotes()
            }
            followUpJob?.cancel()
            if (capturingWithMic) {
                mic.stop()
                capturingWithMic = false
            }
            mutableUi.value = mutableUi.value.copy(
                showSettings = true,
                listening = false,
                waitingForWake = false,
            )
            return
        }
        mutableUi.value = mutableUi.value.copy(showSettings = false)
        resumeAfterTurn()
    }

    fun saveSettings(settings: CompanionSettings, wakeEnabled: Boolean = mutableUi.value.wakeEnabled) {
        viewModelScope.launch {
            try {
                val url = settings.serverUrl.trim().trimEnd('/')
                store.save(url)
                store.saveWakeEnabled(wakeEnabled)
                api.updateBaseUrl(url)
                mutableUi.value = mutableUi.value.copy(
                    settings = mutableUi.value.settings.copy(serverUrl = url),
                    wakeEnabled = wakeEnabled,
                )
                val saved = withContext(Dispatchers.IO) { api.saveSettings(settings.copy(serverUrl = url)) }
                mutableUi.value = mutableUi.value.copy(
                    settings = saved.copy(serverUrl = url),
                    wakeEnabled = wakeEnabled,
                    showSettings = false,
                )
                connect()
                resumeAfterTurn()
            } catch (error: Exception) {
                mutableUi.value = mutableUi.value.copy(
                    error = error.message ?: "BMO could not save those settings.",
                    showSettings = false,
                    wakeEnabled = wakeEnabled,
                )
                store.saveWakeEnabled(wakeEnabled)
                character.handle(CompanionEvents.SYSTEM_ERROR, error.message ?: "")
                connect()
                resumeAfterTurn()
            }
        }
    }

    fun playTrack(track: MusicTrack) {
        music.playUrl(api.musicUrl(track.id), mutableUi.value.settings.volume) {
            mutableUi.value = mutableUi.value.copy(nowPlaying = "")
        }
        mutableUi.value = mutableUi.value.copy(nowPlaying = track.title)
        character.handle(CompanionEvents.EMOTION_HAPPY, "Playing ${track.title}")
    }

    fun stopMusic() {
        music.stop()
        mutableUi.value = mutableUi.value.copy(nowPlaying = "")
    }

    fun onBackground() {
        foreground = false
        if (mutableUi.value.quoting) {
            stopQuotes()
        }
        followUpJob?.cancel()
        lagJob?.cancel()
        mic.stop()
        capturingWithMic = false
        releaseHeldMusic()
        mutableUi.value = mutableUi.value.copy(waitingForWake = false, listening = false, notice = "")
        if (started) {
            character.handle(CompanionEvents.SYSTEM_SLEEP, if (sleeping) "Sleeping" else "Sleeping")
        }
    }

    fun onForeground() {
        foreground = true
        if (!mutableUi.value.connected) {
            connect()
        } else if (started && sleeping) {
            character.handle(CompanionEvents.SYSTEM_SLEEP, "Sleeping")
        } else if (started) {
            character.handle(CompanionEvents.SYSTEM_WAKE)
        }
        resumeAfterTurn()
    }

    private fun reachableServerUrl(): String {
        val current = mutableUi.value.settings.serverUrl.ifBlank { store.load() }
        for (url in ServerStore.fallbackUrls(current)) {
            api.updateBaseUrl(url)
            val ok = try {
                api.health()
            } catch (_: Exception) {
                false
            }
            if (ok) return url
        }
        throw IllegalStateException("BMO's local service is not reachable.")
    }

    private fun scheduleRetry() {
        retryJob?.cancel()
        retryJob = viewModelScope.launch {
            delay(2500)
            connect()
        }
    }

    private fun finishTalk() {
        if (capturingWithMic) {
            mic.finishCapture()
            return
        }
        val wav = recorder.stop()
        handleRecording(wav, fromWake = false)
    }

    private fun onWakeHeard() {
        if (!mutableUi.value.wakeEnabled || mutableUi.value.listening || mutableUi.value.speaking) {
            syncWake()
            return
        }
        if (sleeping) {
            wakeFromSleep()
        }
        openConversationSession()
        awaitingFollowUp = false
        capturingWithMic = true
        mutableUi.value = mutableUi.value.copy(
            listening = true,
            waitingForWake = false,
            conversationOpen = true,
            sleeping = false,
            notice = "I'm listening",
            error = "",
        )
        character.handle(CompanionEvents.VOICE_LISTENING, "I'm listening")
        viewModelScope.launch {
            holdMusicForListen()
            mic.captureUntilSilence(
                listener = { wav -> handleRecording(wav, fromWake = true) },
                waitForSpeechMs = MicEngine.WAIT_FOR_SPEECH_MS,
                maxCaptureMs = MicEngine.MAX_CAPTURE_MS,
                includeRing = true,
            )
        }
    }

    private fun handleRecording(wav: ByteArray, fromWake: Boolean) {
        capturingWithMic = false
        if (sleeping) {
            processing = false
            mutableUi.value = mutableUi.value.copy(listening = false, waitingForWake = false, sleeping = true)
            resumeAfterTurn()
            return
        }
        mutableUi.value = mutableUi.value.copy(listening = false, waitingForWake = false)
        processing = true
        showLagNotice("Listening back")
        viewModelScope.launch {
            try {
                val transcript = withContext(Dispatchers.IO) { api.transcribe(wav) }
                val stripped = WakePhrases.stripWake(transcript).trim()
                val spoken = stripped.ifBlank { if (fromWake) "" else transcript.trim() }
                processing = false
                lagJob?.cancel()
                if (awaitingFollowUp && ConversationCues.isBlankTurn(spoken)) {
                    handleFollowUpSilence()
                    return@launch
                }
                val turn = when {
                    spoken.isNotBlank() -> spoken
                    fromWake -> "Hello"
                    else -> ""
                }
                if (turn.isBlank()) {
                    handleFollowUpSilence()
                    return@launch
                }
                handleUserTurn(turn)
            } catch (error: Exception) {
                processing = false
                lagJob?.cancel()
                val missed = error.message.orEmpty()
                if (awaitingFollowUp && (missed.contains("did not catch") || missed.contains("too short"))) {
                    handleFollowUpSilence()
                    return@launch
                }
                mutableUi.value = mutableUi.value.copy(
                    error = error.message ?: "BMO did not catch that.",
                    notice = "",
                )
                character.handle(CompanionEvents.SYSTEM_ERROR, error.message ?: "")
                resumeAfterTurn()
            }
        }
    }

    private fun handleFollowUpSilence() {
        if (sleeping || !conversationOpen) {
            syncWake()
            return
        }
        followUpMisses += 1
        if (followUpMisses >= 2) {
            closeConversation("")
            return
        }
        viewModelScope.launch {
            releaseHeldMusicNow()
            mutableUi.value = mutableUi.value.copy(notice = "Still here")
            character.handle(CompanionEvents.VOICE_LISTENING, "Still here")
            startFollowUp(MicEngine.FOLLOW_UP_WAIT_MS)
        }
    }

    private fun openConversationSession() {
        conversationOpen = true
        followUpMisses = 0
        mutableUi.value = mutableUi.value.copy(conversationOpen = true)
    }

    private fun closeConversation(spoken: String) {
        conversationOpen = false
        awaitingFollowUp = false
        followUpMisses = 0
        followUpJob?.cancel()
        lagJob?.cancel()
        capturingWithMic = false
        mic.stop()
        if (spoken.isNotBlank()) {
            mutableUi.value = mutableUi.value.copy(
                messages = mutableUi.value.messages + ChatMessage("local-user", "user", spoken),
                conversationOpen = false,
                notice = "",
                listening = false,
            )
        } else {
            mutableUi.value = mutableUi.value.copy(
                conversationOpen = false,
                notice = "Say Hey BMO when you want me",
                listening = false,
            )
        }
        character.handle(CompanionEvents.CONVERSATION_FINISHED, "Here with you")
        if (spoken.isNotBlank()) {
            speak("Okay. Say Hey BMO when you want me.", keepConversation = false)
        } else {
            releaseHeldMusic()
            syncWake()
        }
    }

    private fun handleUserTurn(text: String) {
        val spoken = text.trim()
        if (spoken.isBlank()) {
            resumeAfterTurn()
            return
        }
        if (ConversationCues.wantsSleep(spoken)) {
            enterSleep(spoken)
            return
        }
        if (sleeping) {
            if (ConversationCues.wantsWake(spoken) || WakePhrases.heardWake(spoken, includeWakeUp = true)) {
                wakeFromSleep()
                val remainder = ConversationCues.stripWakeCue(WakePhrases.stripWake(spoken))
                openConversationSession()
                sendText(remainder.ifBlank { "Hello" }, speakReply = true)
                return
            }
            mutableUi.value = mutableUi.value.copy(
                messages = mutableUi.value.messages + ChatMessage("local-user", "user", spoken),
                sleeping = true,
                conversationOpen = false,
                notice = "Say wake up or Hey BMO",
            )
            character.handle(CompanionEvents.SYSTEM_SLEEP, "Sleeping")
            return
        }
        if (conversationOpen && ConversationCues.wantsEnd(spoken)) {
            closeConversation(spoken)
            return
        }
        openConversationSession()
        sendText(spoken, speakReply = true)
    }

    private fun enterSleep(spoken: String) {
        speechToken += 1
        turnToken += 1
        conversationOpen = false
        sleeping = true
        awaitingFollowUp = false
        followUpMisses = 0
        followUpJob?.cancel()
        lagJob?.cancel()
        visemeJob?.cancel()
        capturingWithMic = false
        processing = false
        mic.stop()
        speech.stop()
        mutableUi.value = mutableUi.value.copy(
            messages = mutableUi.value.messages + ChatMessage("local-user", "user", spoken),
            conversationOpen = false,
            sleeping = true,
            listening = false,
            speaking = false,
            waitingForWake = false,
            notice = "Say wake up or Hey BMO",
        )
        character.handle(CompanionEvents.SYSTEM_SLEEP, "Sleeping")
        releaseHeldMusic()
        speak("Okay. Going to sleep.", keepConversation = false)
    }

    private fun wakeFromSleep() {
        speechToken += 1
        turnToken += 1
        speech.stop()
        lagJob?.cancel()
        visemeJob?.cancel()
        sleeping = false
        mutableUi.value = mutableUi.value.copy(sleeping = false, speaking = false, notice = "Waking up")
        character.handle(CompanionEvents.SYSTEM_WAKE, "Waking up")
    }

    private fun resumeAfterTurn() {
        if (sleeping) {
            character.handle(CompanionEvents.SYSTEM_SLEEP, "Sleeping")
            mutableUi.value = mutableUi.value.copy(
                sleeping = true,
                conversationOpen = false,
                notice = "Say wake up or Hey BMO",
            )
            syncWake()
            return
        }
        if (conversationOpen && mutableUi.value.wakeEnabled && foreground && !mutableUi.value.showSettings) {
            startFollowUp(MicEngine.FOLLOW_UP_WAIT_MS)
        } else {
            syncWake()
        }
    }

    private fun startFollowUp(waitForSpeechMs: Int) {
        followUpJob?.cancel()
        lagJob?.cancel()
        followUpJob = viewModelScope.launch {
            delay(350)
            if (!foreground || !conversationOpen || sleeping || mutableUi.value.showSettings) {
                syncWake()
                return@launch
            }
            if (mutableUi.value.speaking || processing) return@launch
            awaitingFollowUp = true
            capturingWithMic = true
            mutableUi.value = mutableUi.value.copy(
                listening = true,
                waitingForWake = false,
                conversationOpen = true,
                notice = if (followUpMisses > 0) "Still here" else "I'm listening",
                error = "",
            )
            character.handle(
                CompanionEvents.VOICE_LISTENING,
                if (followUpMisses > 0) "Still here" else "I'm listening",
            )
            duckMusicForListen()
            mic.captureUntilSilence(
                listener = { wav -> handleRecording(wav, fromWake = false) },
                waitForSpeechMs = waitForSpeechMs,
                maxCaptureMs = MicEngine.MAX_CAPTURE_MS,
                includeRing = false,
                onSpeechStarted = {
                    viewModelScope.launch { holdMusicForListen() }
                },
            )
        }
    }

    private fun showLagNotice(initial: String) {
        if (sleeping) return
        lagJob?.cancel()
        mutableUi.value = mutableUi.value.copy(notice = initial)
        character.handle(CompanionEvents.VOICE_PROCESSING, initial)
        lagJob = viewModelScope.launch {
            delay(1400)
            if (processing && !sleeping && !mutableUi.value.speaking && !mutableUi.value.listening) {
                mutableUi.value = mutableUi.value.copy(notice = "One moment")
                character.handle(CompanionEvents.VOICE_PROCESSING, "One moment")
            }
            delay(2200)
            if (processing && !sleeping && !mutableUi.value.speaking && !mutableUi.value.listening) {
                mutableUi.value = mutableUi.value.copy(notice = "Still thinking")
                character.handle(CompanionEvents.VOICE_PROCESSING, "Still thinking")
            }
        }
    }

    private fun syncWake() {
        val ui = mutableUi.value
        val shouldListen = foreground &&
            micPermission &&
            micReady &&
            ui.wakeEnabled &&
            ui.connected &&
            !ui.listening &&
            !ui.speaking &&
            !processing &&
            !ui.showSettings &&
            !ui.quoting &&
            !conversationOpen
        if (shouldListen) {
            if (!ui.waitingForWake) {
                mutableUi.value = ui.copy(
                    waitingForWake = true,
                    notice = if (sleeping) "Say wake up or Hey BMO" else "",
                    sleeping = sleeping,
                )
                duckMusicForWake()
                mic.startWake({ onWakeHeard() }, includeWakeUp = sleeping)
            }
        } else {
            if (!ui.listening) {
                mic.stop()
            }
            if (ui.waitingForWake) {
                mutableUi.value = ui.copy(waitingForWake = false)
            }
        }
    }

    private fun sendText(text: String, speakReply: Boolean) {
        if (sleeping) return
        if (conversationId.isBlank()) {
            mutableUi.value = mutableUi.value.copy(error = "Waiting for the local service.")
            connect()
            return
        }
        val token = turnToken
        processing = true
        if (ConversationCues.wantsJoke(text)) {
            character.beginJoke()
        }
        viewModelScope.launch {
            if (sleeping || token != turnToken) return@launch
            showLagNotice("One moment")
            mutableUi.value = mutableUi.value.copy(
                messages = mutableUi.value.messages + ChatMessage("local-user", "user", text),
                liveText = "",
                error = "",
            )
            try {
                val turn = withContext(Dispatchers.IO) {
                    DeviceLocation.refresh(getApplication())
                    api.streamMessage(
                        conversationId = conversationId,
                        content = text,
                        onStatus = { detail ->
                            viewModelScope.launch {
                                if (sleeping || token != turnToken) return@launch
                                mutableUi.value = mutableUi.value.copy(notice = detail)
                                character.handle(CompanionEvents.VOICE_PROCESSING, detail)
                            }
                        },
                        onToken = { live ->
                            if (sleeping || token != turnToken) return@streamMessage
                            mutableUi.value = mutableUi.value.copy(liveText = live)
                        },
                        onCompanion = { event, detail ->
                            if (sleeping || token != turnToken) return@streamMessage
                            if (event != CompanionEvents.CONVERSATION_FINISHED) {
                                viewModelScope.launch {
                                    if (sleeping || token != turnToken) return@launch
                                    character.handle(event, detail)
                                }
                            }
                        },
                        onError = { detail ->
                            viewModelScope.launch {
                                if (sleeping || token != turnToken) return@launch
                                mutableUi.value = mutableUi.value.copy(error = detail, notice = "")
                                character.handle(CompanionEvents.SYSTEM_ERROR, detail)
                            }
                        },
                    )
                }
                val reply = turn.text
                if (sleeping || token != turnToken) return@launch
                processing = false
                lagJob?.cancel()
                if (turn.emotion.isNotBlank()) {
                    character.handle("emotion.${turn.emotion}")
                }
                if (reply.isBlank()) {
                    mutableUi.value = mutableUi.value.copy(
                        liveText = "",
                        error = mutableUi.value.error.ifBlank { "BMO could not answer." },
                        notice = "",
                    )
                    character.handle(CompanionEvents.SYSTEM_ERROR, "BMO could not answer.")
                    resumeAfterTurn()
                    return@launch
                }
                mutableUi.value = mutableUi.value.copy(
                    liveText = "",
                    messages = mutableUi.value.messages + ChatMessage("local-bmo", "assistant", reply),
                )
                if (speakReply) {
                    speak(reply)
                } else {
                    character.handle(CompanionEvents.CONVERSATION_FINISHED)
                    resumeAfterTurn()
                }
            } catch (error: Exception) {
                if (sleeping || token != turnToken) return@launch
                processing = false
                lagJob?.cancel()
                mutableUi.value = mutableUi.value.copy(
                    error = error.message ?: "The reply failed.",
                    notice = "",
                )
                character.handle(CompanionEvents.SYSTEM_ERROR, error.message ?: "")
                resumeAfterTurn()
            }
        }
    }

    private suspend fun speakAndWait(text: String, status: String) {
        val token = ++speechToken
        val spoken = withContext(Dispatchers.IO) { api.speak(text) }
        if (token != speechToken) return
        if (spoken.voiceError.isNotBlank() || spoken.audio.isEmpty()) {
            throw IllegalStateException(spoken.voiceError.ifBlank { "BMO could not speak that quote." })
        }
        mutableUi.value = mutableUi.value.copy(speaking = true, notice = text)
        character.handle(CompanionEvents.VOICE_SPEAKING, status)
        startVisemes(spoken.visemes)
        suspendCancellableCoroutine { continuation ->
            speech.play(
                wav = spoken.audio,
                cacheDir = getApplication<Application>().cacheDir,
                volume = mutableUi.value.settings.volume,
            ) {
                if (token == speechToken) {
                    visemeJob?.cancel()
                    mutableUi.value = mutableUi.value.copy(speaking = false)
                }
                if (continuation.isActive) {
                    continuation.resume(Unit)
                }
            }
            continuation.invokeOnCancellation {
                speech.stop()
            }
        }
    }

    private fun speak(reply: String, keepConversation: Boolean = conversationOpen) {
        val token = ++speechToken
        processing = true
        if (sleeping) mic.stop()
        viewModelScope.launch {
            try {
                if (!sleeping) showLagNotice("One moment")
                holdMusicForListen()
                val spoken = withContext(Dispatchers.IO) { api.speak(reply) }
                if (token != speechToken) return@launch
                lagJob?.cancel()
                if (spoken.voiceError.isNotBlank() || spoken.audio.isEmpty()) {
                    processing = false
                    finishSpeech(keepConversation)
                    return@launch
                }
                processing = false
                if (sleeping) {
                    mutableUi.value = mutableUi.value.copy(
                        speaking = true,
                        sleeping = true,
                        conversationOpen = false,
                        notice = "Say wake up or Hey BMO",
                    )
                    character.handle(CompanionEvents.SYSTEM_SLEEP, "Sleeping")
                } else {
                    mutableUi.value = mutableUi.value.copy(speaking = true, notice = "")
                    character.handle(CompanionEvents.VOICE_SPEAKING)
                    startVisemes(spoken.visemes)
                }
                speech.play(
                    wav = spoken.audio,
                    cacheDir = getApplication<Application>().cacheDir,
                    volume = mutableUi.value.settings.volume,
                ) {
                    if (token != speechToken) return@play
                    visemeJob?.cancel()
                    mutableUi.value = mutableUi.value.copy(
                        speaking = false,
                        notice = if (sleeping) "Say wake up or Hey BMO" else "",
                    )
                    finishSpeech(keepConversation)
                }
            } catch (error: Exception) {
                if (token != speechToken) return@launch
                processing = false
                lagJob?.cancel()
                releaseHeldMusic()
                if (sleeping) {
                    character.handle(CompanionEvents.SYSTEM_SLEEP, "Sleeping")
                    resumeAfterTurn()
                } else {
                    character.handle(CompanionEvents.SYSTEM_ERROR, error.message ?: "")
                    if (keepConversation) resumeAfterTurn() else syncWake()
                }
            }
        }
    }

    private fun finishSpeech(keepConversation: Boolean) {
        if (sleeping) {
            resumeAfterTurn()
            return
        }
        if (!character.finishJoke()) {
            character.handle(CompanionEvents.CONVERSATION_FINISHED)
        }
        viewModelScope.launch {
            releaseHeldMusicNow()
            if (keepConversation) {
                resumeAfterTurn()
            } else {
                syncWake()
            }
        }
    }

    private suspend fun holdMusicForListen() {
        withContext(Dispatchers.IO) {
            runCatching { api.holdMusic() }
        }
    }

    private fun duckMusicForWake() {
        viewModelScope.launch(Dispatchers.IO) {
            runCatching { api.duckMusic() }
        }
    }

    private suspend fun duckMusicForListen() {
        withContext(Dispatchers.IO) {
            runCatching { api.duckMusic() }
        }
    }

    private fun releaseHeldMusic() {
        viewModelScope.launch(Dispatchers.IO) {
            runCatching { api.releaseMusic() }
        }
    }

    private suspend fun releaseHeldMusicNow() {
        withContext(Dispatchers.IO) {
            runCatching { api.releaseMusic() }
        }
    }

    private fun startVisemes(events: List<VisemeEvent>) {
        visemeJob?.cancel()
        visemeJob = viewModelScope.launch {
            var waited = 0
            while (!speech.isPlaying() && waited < 50 && mutableUi.value.speaking) {
                delay(40)
                waited += 1
            }
            while (speech.isPlaying() && mutableUi.value.speaking) {
                val now = speech.positionMs()
                val current = events.lastOrNull { it.timeMs <= now }
                if (current != null) {
                    character.setViseme(current.viseme, current.energy)
                } else if (events.isEmpty()) {
                    character.setViseme(2, 0.45f)
                }
                delay(40)
            }
        }
    }

    private fun startMusicWatch() {
        if (musicJob?.isActive == true) return
        musicJob = viewModelScope.launch {
            while (true) {
                val playing = withContext(Dispatchers.IO) {
                    runCatching { api.musicPlaying() }.getOrDefault(false)
                }
                character.setMusicPlaying(playing)
                delay(700)
            }
        }
    }

    override fun onCleared() {
        retryJob?.cancel()
        lagJob?.cancel()
        followUpJob?.cancel()
        quoteJob?.cancel()
        musicJob?.cancel()
        mic.release()
        speech.stop()
        music.stop()
        super.onCleared()
    }
}
