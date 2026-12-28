package com.bmo.companion.data

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.AutomaticGainControl
import android.media.audiofx.NoiseSuppressor
import android.os.Handler
import android.os.Looper
import org.vosk.Model
import org.vosk.Recognizer
import org.vosk.android.StorageService
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.sqrt

class MicEngine(private val context: Context) {
    private val main = Handler(Looper.getMainLooper())
    private var model: Model? = null
    private var recognizer: Recognizer? = null
    private var recorder: AudioRecord? = null
    private var echoCanceler: AcousticEchoCanceler? = null
    private var noiseSuppressor: NoiseSuppressor? = null
    private var gainControl: AutomaticGainControl? = null
    private var thread: Thread? = null
    @Volatile private var mode = Mode.IDLE
    @Volatile private var running = false
    @Volatile private var ready = false
    private val ring = ByteArrayOutputStream()
    private val captured = ByteArrayOutputStream()
    private var onWake: (() -> Unit)? = null
    private var onCapture: ((ByteArray) -> Unit)? = null
    private var onSpeechStarted: (() -> Unit)? = null
    private var heardSpeech = false
    private var silentMs = 0
    private var capturedMs = 0
    private var wakeLatched = false
    private var listenForWakeUp = false
    private var waitForSpeechMs = WAIT_FOR_SPEECH_MS
    private var maxCaptureMs = MAX_CAPTURE_MS
    private var silenceMs = SILENCE_MS

    fun isReady(): Boolean = ready

    fun prepare(onReady: () -> Unit, onError: (String) -> Unit) {
        val assets = context.assets.list(MODEL_ASSET)
        if (assets.isNullOrEmpty()) {
            onError("The wake-word model is missing from this app.")
            return
        }
        StorageService.unpack(
            context.applicationContext,
            MODEL_ASSET,
            "model",
            { unpacked ->
                model = unpacked
                recognizer = Recognizer(unpacked, SAMPLE_RATE.toFloat())
                ready = true
                main.post(onReady)
            },
            { error ->
                main.post { onError(error.message ?: "BMO could not load wake-word listening.") }
            },
        )
    }

    fun startWake(listener: () -> Unit, includeWakeUp: Boolean = false) {
        if (!ready) return
        onWake = listener
        listenForWakeUp = includeWakeUp
        wakeLatched = false
        recognizer?.reset()
        mode = Mode.WAKE
        ensureRecording()
    }

    fun captureUntilSilence(
        listener: (ByteArray) -> Unit,
        waitForSpeechMs: Int = WAIT_FOR_SPEECH_MS,
        maxCaptureMs: Int = MAX_CAPTURE_MS,
        includeRing: Boolean = true,
        onSpeechStarted: (() -> Unit)? = null,
    ) {
        onCapture = listener
        this.onSpeechStarted = onSpeechStarted
        this.waitForSpeechMs = waitForSpeechMs
        this.maxCaptureMs = maxCaptureMs
        synchronized(captured) {
            captured.reset()
            if (includeRing) {
                captured.write(snapshotRing())
            }
        }
        heardSpeech = false
        silentMs = 0
        capturedMs = 0
        mode = Mode.CAPTURE
        ensureRecording()
    }

    fun finishCapture() {
        completeCapture()
    }

    fun stop() {
        mode = Mode.IDLE
        running = false
        onWake = null
        onCapture = null
        onSpeechStarted = null
        stopRecorder()
    }

    fun release() {
        stop()
        recognizer?.close()
        recognizer = null
        model?.close()
        model = null
        ready = false
    }

    @SuppressLint("MissingPermission")
    private fun ensureRecording() {
        if (thread?.isAlive == true) return
        val min = AudioRecord.getMinBufferSize(SAMPLE_RATE, CHANNEL, ENCODING)
        val record = AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION,
            SAMPLE_RATE,
            CHANNEL,
            ENCODING,
            min * 2,
        )
        recorder = record
        attachEffects(record.audioSessionId)
        running = true
        record.startRecording()
        thread = Thread {
            val buffer = ByteArray(min)
            while (running) {
                val read = record.read(buffer, 0, buffer.size)
                if (read > 0) {
                    onAudio(buffer, read)
                }
            }
        }.also { it.start() }
    }

    private fun onAudio(buffer: ByteArray, read: Int) {
        appendRing(buffer, read)
        when (mode) {
            Mode.WAKE -> detectWake(buffer, read)
            Mode.CAPTURE -> collectCommand(buffer, read)
            Mode.IDLE, Mode.HOLD -> Unit
        }
    }

    private fun detectWake(buffer: ByteArray, read: Int) {
        val rec = recognizer ?: return
        val finished = rec.acceptWaveForm(buffer, read)
        val heard = WakePhrases.textFromVosk(if (finished) rec.result else rec.partialResult)
        if (!wakeLatched && WakePhrases.heardWake(heard, listenForWakeUp)) {
            wakeLatched = true
            val callback = onWake
            mode = Mode.HOLD
            main.post { callback?.invoke() }
        }
    }

    private fun collectCommand(buffer: ByteArray, read: Int) {
        synchronized(captured) { captured.write(buffer, 0, read) }
        val chunkMs = (read / 32).coerceAtLeast(1)
        capturedMs += chunkMs
        val speaking = rms(buffer, read) >= SPEECH_RMS
        if (speaking) {
            if (!heardSpeech) {
                val started = onSpeechStarted
                onSpeechStarted = null
                if (started != null) {
                    main.post { started.invoke() }
                }
            }
            heardSpeech = true
            silentMs = 0
        } else if (heardSpeech) {
            silentMs += chunkMs
        }
        val finished = (heardSpeech && silentMs >= silenceMs) ||
            capturedMs >= maxCaptureMs ||
            (!heardSpeech && capturedMs >= waitForSpeechMs)
        if (finished) {
            completeCapture()
        }
    }

    private fun completeCapture() {
        val wav: ByteArray
        val callback: ((ByteArray) -> Unit)?
        synchronized(this) {
            if (mode != Mode.CAPTURE) return
            wav = wavFromPcm(synchronized(captured) { captured.toByteArray() })
            callback = onCapture
            onCapture = null
            onSpeechStarted = null
            mode = Mode.HOLD
        }
        main.post { callback?.invoke(wav) }
    }

    private fun appendRing(buffer: ByteArray, read: Int) {
        synchronized(ring) {
            ring.write(buffer, 0, read)
            val extra = ring.size() - RING_BYTES
            if (extra > 0) {
                val kept = ring.toByteArray().copyOfRange(extra, ring.size())
                ring.reset()
                ring.write(kept)
            }
        }
    }

    private fun snapshotRing(): ByteArray = synchronized(ring) { ring.toByteArray() }

    private fun stopRecorder() {
        running = false
        val active = thread
        thread = null
        active?.join(400)
        recorder?.apply {
            try {
                stop()
            } catch (_: Exception) {
            }
            release()
        }
        recorder = null
        releaseEffects()
    }

    private fun attachEffects(sessionId: Int) {
        releaseEffects()
        echoCanceler = enableEffect(AcousticEchoCanceler.isAvailable()) {
            AcousticEchoCanceler.create(sessionId)
        }
        noiseSuppressor = enableEffect(NoiseSuppressor.isAvailable()) {
            NoiseSuppressor.create(sessionId)
        }
        gainControl = enableEffect(AutomaticGainControl.isAvailable()) {
            AutomaticGainControl.create(sessionId)
        }
    }

    private fun <T> enableEffect(available: Boolean, create: () -> T?): T? {
        if (!available) return null
        return try {
            val effect = create()
            when (effect) {
                is AcousticEchoCanceler -> effect.enabled = true
                is NoiseSuppressor -> effect.enabled = true
                is AutomaticGainControl -> effect.enabled = true
            }
            effect
        } catch (_: Exception) {
            null
        }
    }

    private fun releaseEffects() {
        echoCanceler?.release()
        noiseSuppressor?.release()
        gainControl?.release()
        echoCanceler = null
        noiseSuppressor = null
        gainControl = null
    }

    private fun rms(buffer: ByteArray, read: Int): Double {
        var sum = 0.0
        var count = 0
        var i = 0
        while (i + 1 < read) {
            val sample = (buffer[i].toInt() and 0xff) or (buffer[i + 1].toInt() shl 8)
            val signed = sample.toShort().toInt()
            sum += signed * signed.toDouble()
            count += 1
            i += 2
        }
        if (count == 0) return 0.0
        return sqrt(sum / count)
    }

    private fun wavFromPcm(pcmBytes: ByteArray): ByteArray {
        val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        val dataSize = pcmBytes.size
        header.put("RIFF".toByteArray())
        header.putInt(36 + dataSize)
        header.put("WAVE".toByteArray())
        header.put("fmt ".toByteArray())
        header.putInt(16)
        header.putShort(1)
        header.putShort(1)
        header.putInt(SAMPLE_RATE)
        header.putInt(SAMPLE_RATE * 2)
        header.putShort(2)
        header.putShort(16)
        header.put("data".toByteArray())
        header.putInt(dataSize)
        return header.array() + pcmBytes
    }

    private enum class Mode { IDLE, WAKE, HOLD, CAPTURE }

    companion object {
        private const val MODEL_ASSET = "model-en-us"
        private const val SAMPLE_RATE = 16000
        private const val CHANNEL = AudioFormat.CHANNEL_IN_MONO
        private const val ENCODING = AudioFormat.ENCODING_PCM_16BIT
        private const val RING_BYTES = SAMPLE_RATE * 2 * 2
        private const val SPEECH_RMS = 650.0
        const val SILENCE_MS = 1400
        const val WAIT_FOR_SPEECH_MS = 8000
        const val FOLLOW_UP_WAIT_MS = 10000
        const val MAX_CAPTURE_MS = 16000
    }
}
