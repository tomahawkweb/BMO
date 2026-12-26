package com.bmo.companion.data

import android.media.AudioAttributes
import android.media.MediaPlayer
import java.io.File

class SpeechPlayer {
    private var player: MediaPlayer? = null

    fun play(
        wav: ByteArray,
        cacheDir: File,
        volume: Float,
        onComplete: () -> Unit,
    ) {
        stop()
        if (wav.isEmpty()) {
            onComplete()
            return
        }
        val file = File(cacheDir, "bmo-speech.wav")
        file.writeBytes(wav)
        val media = MediaPlayer()
        media.setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build(),
        )
        media.setDataSource(file.absolutePath)
        media.setVolume(volume, volume)
        media.setOnCompletionListener {
            stop()
            onComplete()
        }
        media.prepare()
        media.start()
        player = media
    }

    fun playUrl(url: String, volume: Float, onComplete: () -> Unit) {
        stop()
        val media = MediaPlayer()
        media.setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                .build(),
        )
        media.setDataSource(url)
        media.setVolume(volume, volume)
        media.setOnCompletionListener {
            stop()
            onComplete()
        }
        media.setOnPreparedListener { it.start() }
        media.prepareAsync()
        player = media
    }

    fun positionMs(): Int = player?.currentPosition ?: 0

    fun isPlaying(): Boolean = player?.isPlaying == true

    fun stop() {
        player?.apply {
            try {
                stop()
            } catch (_: Exception) {
            }
            release()
        }
        player = null
    }
}
