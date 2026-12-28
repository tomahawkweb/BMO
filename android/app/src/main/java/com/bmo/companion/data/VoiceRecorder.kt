package com.bmo.companion.data

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.AutomaticGainControl
import android.media.audiofx.NoiseSuppressor
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder

class VoiceRecorder {
    private var recorder: AudioRecord? = null
    private var thread: Thread? = null
    private var echoCanceler: AcousticEchoCanceler? = null
    private var noiseSuppressor: NoiseSuppressor? = null
    private var gainControl: AutomaticGainControl? = null
    private val pcm = ByteArrayOutputStream()
    @Volatile private var running = false

    @SuppressLint("MissingPermission")
    fun start() {
        stopQuietly()
        pcm.reset()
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
                    synchronized(pcm) { pcm.write(buffer, 0, read) }
                }
            }
        }.also { it.start() }
    }

    fun stop(): ByteArray {
        running = false
        thread?.join(500)
        thread = null
        recorder?.apply {
            try {
                stop()
            } catch (_: Exception) {
            }
            release()
        }
        recorder = null
        releaseEffects()
        val samples = synchronized(pcm) { pcm.toByteArray() }
        return wavFromPcm(samples)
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

    private fun stopQuietly() {
        if (running) {
            stop()
        }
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

    companion object {
        private const val SAMPLE_RATE = 16000
        private const val CHANNEL = AudioFormat.CHANNEL_IN_MONO
        private const val ENCODING = AudioFormat.ENCODING_PCM_16BIT
    }
}
