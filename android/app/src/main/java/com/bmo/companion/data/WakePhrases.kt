package com.bmo.companion.data

object WakePhrases {
    private val wakeRegex = Regex(
        """\b(?:hey\s+)?(?:bmo|bemo|beemo|bimo|be\s+mo|bee\s+mo|be\s+more|beam\s+o)\b""",
    )
    private val wakeUpRegex = Regex(
        """\b(?:please\s+)?(?:wake\s*up|wakeup|good\s+morning)\b""",
    )

    fun heardWake(text: String, includeWakeUp: Boolean = false): Boolean {
        val cleaned = normalize(text)
        return wakeRegex.containsMatchIn(cleaned) ||
            (includeWakeUp && wakeUpRegex.containsMatchIn(cleaned))
    }

    fun stripWake(text: String): String {
        val cleaned = normalize(text)
            .replace(wakeRegex, " ")
            .replace(wakeUpRegex, " ")
            .replace(Regex("\\s+"), " ")
            .trim()
        return cleaned
    }

    fun textFromVosk(json: String): String {
        val partial = Regex(""""partial"\s*:\s*"([^"]*)"""").find(json)?.groupValues?.get(1)
        val full = Regex(""""text"\s*:\s*"([^"]*)"""").find(json)?.groupValues?.get(1)
        return (full ?: partial ?: "").trim()
    }

    private fun normalize(text: String): String =
        text.lowercase()
            .replace(Regex("[^a-z\\s]"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()
}
