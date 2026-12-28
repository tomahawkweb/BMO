package com.bmo.companion.data

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class ChatMessage(val id: String, val role: String, val content: String)

data class ChatTurn(val text: String, val emotion: String)

data class Conversation(val id: String, val messages: List<ChatMessage>)

data class VisemeEvent(val timeMs: Int, val viseme: Int, val energy: Float)

data class SpokenReply(
    val transcript: String,
    val reply: String,
    val audio: ByteArray,
    val visemes: List<VisemeEvent>,
    val voiceError: String,
)

data class MusicTrack(val id: String, val title: String)

data class BmoQuote(val id: String, val text: String)

data class CompanionSettings(
    val userName: String,
    val memoryEnabled: Boolean,
    val voiceName: String,
    val speakingSpeed: Float,
    val volume: Float,
    val voices: List<String>,
    val serverUrl: String,
)

class BmoApi(private var baseUrl: String) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(180, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .build()

    fun updateBaseUrl(url: String) {
        baseUrl = url.trimEnd('/')
    }

    fun health(): Boolean {
        val request = Request.Builder().url("$baseUrl/api/health").get().build()
        client.newCall(request).execute().use { response ->
            return response.isSuccessful
        }
    }

    fun openConversation(): Conversation {
        val body = postJson("/api/conversations/open", JSONObject())
        return parseConversation(body)
    }

    fun transcribe(wav: ByteArray): String {
        val payload = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart(
                "recording",
                "speech.wav",
                wav.toRequestBody("audio/wav".toMediaType()),
            )
            .build()
        val request = Request.Builder().url("$baseUrl/api/transcribe").post(payload).build()
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw IllegalStateException(detailOf(text, "BMO could not hear that."))
            }
            return JSONObject(text).optString("transcript")
        }
    }

    fun streamMessage(
        conversationId: String,
        content: String,
        onStatus: (String) -> Unit,
        onToken: (String) -> Unit,
        onCompanion: (String, String) -> Unit,
        onError: (String) -> Unit,
    ): ChatTurn {
        val request = Request.Builder()
            .url("$baseUrl/api/conversations/$conversationId/messages")
            .post(JSONObject().put("content", content).toString().toRequestBody(JSON))
            .withLocation()
            .build()
        val assembled = StringBuilder()
        var emotion = ""
        var failure = ""
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) {
                throw IllegalStateException("BMO could not answer.")
            }
            val source = response.body?.source() ?: return ChatTurn("", "")
            var event = "message"
            while (!source.exhausted()) {
                val line = source.readUtf8Line() ?: break
                when {
                    line.startsWith("event:") -> event = line.substringAfter("event:").trim()
                    line.startsWith("data:") -> {
                        val payload = JSONObject(line.substringAfter("data:").trim().ifBlank { "{}" })
                        when (event) {
                            "status" -> onStatus(payload.optString("detail"))
                            "token" -> {
                                val token = payload.optString("text")
                                assembled.append(token)
                                onToken(assembled.toString())
                            }
                            "companion" -> onCompanion(
                                payload.optString("event"),
                                payload.optString("detail"),
                            )
                            "error" -> {
                                failure = payload.optString("detail").ifBlank { "BMO could not answer." }
                                onError(failure)
                            }
                            "done" -> {
                                val done = payload.optString("text")
                                if (done.isNotBlank()) {
                                    assembled.clear()
                                    assembled.append(done)
                                }
                                emotion = payload.optString("emotion")
                            }
                        }
                    }
                }
            }
        }
        val reply = assembled.toString().trim()
        if (reply.isBlank() && failure.isNotBlank()) {
            throw IllegalStateException(failure)
        }
        return ChatTurn(reply, emotion.trim())
    }

    fun speak(text: String): SpokenReply {
        val body = postJson("/api/speak", JSONObject().put("text", text))
        val audio = android.util.Base64.decode(body.optString("audio_base64"), android.util.Base64.DEFAULT)
        return SpokenReply(
            transcript = body.optString("transcript"),
            reply = body.optString("reply"),
            audio = audio,
            visemes = parseVisemes(body.optJSONArray("visemes")),
            voiceError = body.optString("voice_error"),
        )
    }

    fun settings(): CompanionSettings {
        val body = getJson("/api/settings")
        val voices = mutableListOf<String>()
        val array = body.optJSONArray("voices") ?: JSONArray()
        for (i in 0 until array.length()) {
            voices.add(array.optString(i))
        }
        return CompanionSettings(
            userName = body.optString("user_name", "Daniel"),
            memoryEnabled = body.optBoolean("memory_enabled", true),
            voiceName = body.optString("voice_name"),
            speakingSpeed = body.optDouble("speaking_speed", 1.0).toFloat(),
            volume = body.optDouble("volume", 1.0).toFloat(),
            voices = voices,
            serverUrl = baseUrl,
        )
    }

    fun saveSettings(settings: CompanionSettings): CompanionSettings {
        val payload = JSONObject()
            .put("user_name", settings.userName)
            .put("memory_enabled", settings.memoryEnabled)
            .put("voice_name", settings.voiceName)
            .put("speaking_speed", settings.speakingSpeed.toDouble())
            .put("volume", settings.volume.toDouble())
        val request = Request.Builder()
            .url("$baseUrl/api/settings")
            .put(payload.toString().toRequestBody(JSON))
            .build()
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw IllegalStateException(detailOf(text, "Settings could not be saved."))
            }
        }
        return settings()
    }

    fun quotes(): List<BmoQuote> {
        val body = getJson("/api/quotes")
        val quotes = mutableListOf<BmoQuote>()
        val array = body.optJSONArray("quotes") ?: JSONArray()
        for (i in 0 until array.length()) {
            val item = array.getJSONObject(i)
            quotes.add(BmoQuote(item.optString("id"), item.optString("text")))
        }
        return quotes
    }

    fun music(): List<MusicTrack> {
        val body = getJson("/api/music")
        val tracks = mutableListOf<MusicTrack>()
        val array = body.optJSONArray("tracks") ?: JSONArray()
        for (i in 0 until array.length()) {
            val item = array.getJSONObject(i)
            tracks.add(MusicTrack(item.optString("id"), item.optString("title")))
        }
        return tracks
    }

    fun musicUrl(trackId: String): String = "$baseUrl/api/music/$trackId"

    fun musicPlaying(): Boolean {
        return getJson("/api/music/status").optString("state") == "playing"
    }

    fun holdMusic() {
        postJson("/api/music/hold", JSONObject())
    }

    fun duckMusic() {
        postJson("/api/music/duck", JSONObject())
    }

    fun releaseMusic() {
        postJson("/api/music/release", JSONObject())
    }

    private fun parseConversation(body: JSONObject): Conversation {
        val messages = mutableListOf<ChatMessage>()
        val array = body.optJSONArray("messages") ?: JSONArray()
        for (i in 0 until array.length()) {
            val item = array.getJSONObject(i)
            messages.add(
                ChatMessage(
                    id = item.optString("id"),
                    role = item.optString("role"),
                    content = item.optString("content"),
                ),
            )
        }
        return Conversation(body.optString("id"), messages)
    }

    private fun parseVisemes(array: JSONArray?): List<VisemeEvent> {
        if (array == null) return emptyList()
        val events = mutableListOf<VisemeEvent>()
        for (i in 0 until array.length()) {
            val item = array.getJSONObject(i)
            events.add(
                VisemeEvent(
                    timeMs = item.optInt("time_ms"),
                    viseme = item.optInt("viseme"),
                    energy = item.optDouble("energy", 0.4).toFloat(),
                ),
            )
        }
        return events
    }

    private fun Request.Builder.withLocation(): Request.Builder {
        val coordinates = DeviceLocation.coordinates() ?: return this
        return header("X-BMO-Latitude", coordinates.first.toString())
            .header("X-BMO-Longitude", coordinates.second.toString())
    }

    private fun getJson(path: String): JSONObject {
        val request = Request.Builder().url("$baseUrl$path").get().build()
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw IllegalStateException(detailOf(text, "BMO is not reachable."))
            }
            return JSONObject(text)
        }
    }

    private fun postJson(path: String, payload: JSONObject): JSONObject {
        val request = Request.Builder()
            .url("$baseUrl$path")
            .post(payload.toString().toRequestBody(JSON))
            .build()
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw IllegalStateException(detailOf(text, "BMO could not complete that."))
            }
            return JSONObject(text.ifBlank { "{}" })
        }
    }

    private fun detailOf(text: String, fallback: String): String {
        return try {
            JSONObject(text).optString("detail").ifBlank { fallback }
        } catch (_: Exception) {
            fallback
        }
    }

    companion object {
        private val JSON = "application/json; charset=utf-8".toMediaType()
    }
}
