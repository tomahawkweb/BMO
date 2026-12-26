package com.bmo.companion.data

object ConversationCues {
    private val endPhrases = setOf(
        "goodbye",
        "good bye",
        "bye",
        "bye bye",
        "that's all",
        "that is all",
        "thats all",
        "that's it",
        "that is it",
        "thats it",
        "stop listening",
        "never mind",
        "nevermind",
        "thanks that's all",
        "thank you that's all",
        "thanks thats all",
        "thank you thats all",
    )

    fun wantsEnd(text: String): Boolean {
        val cleaned = normalize(text)
        if (cleaned.isBlank()) return false
        if (cleaned in endPhrases) return true
        return endPhrases.any { phrase ->
            cleaned == phrase || cleaned.endsWith(" $phrase")
        }
    }

    fun isBlankTurn(text: String): Boolean {
        val cleaned = normalize(text)
        return cleaned.isBlank() || cleaned in setOf("uh", "um", "hmm", "huh")
    }

    fun wantsSleep(text: String): Boolean {
        val cleaned = normalize(text)
        if (cleaned.isBlank()) return false
        if (cleaned in sleepPhrases) return true
        return sleepPhrases.filter { it != "sleep" }.any { phrase ->
            cleaned.startsWith("$phrase ") || cleaned.endsWith(" $phrase")
        }
    }

    fun wantsWake(text: String): Boolean = matchesCue(text, wakePhrases)

    fun wantsJoke(text: String): Boolean {
        val cleaned = normalize(text)
        if (cleaned.isBlank()) return false
        if (cleaned.contains("joke") || cleaned.contains("jokes")) return true
        return cleaned.contains("make me laugh") || cleaned.contains("something funny")
    }

    fun stripWakeCue(text: String): String {
        var cleaned = normalize(text)
        for (phrase in wakePhrases.sortedByDescending { it.length }) {
            if (cleaned == phrase) return ""
            if (cleaned.startsWith("$phrase ")) {
                cleaned = cleaned.removePrefix("$phrase ").trim()
            }
        }
        return cleaned
    }

    private fun matchesCue(text: String, phrases: Set<String>): Boolean {
        val cleaned = normalize(text)
        if (cleaned.isBlank()) return false
        if (cleaned in phrases) return true
        return phrases.any { phrase ->
            cleaned == phrase ||
                cleaned.startsWith("$phrase ") ||
                cleaned.endsWith(" $phrase")
        }
    }

    private val sleepPhrases = setOf(
        "go to sleep",
        "goto sleep",
        "sleep",
        "sleep now",
        "please sleep",
        "time to sleep",
        "good night",
        "goodnight",
        "night night",
    )

    private val wakePhrases = setOf(
        "wake up",
        "wakeup",
        "please wake up",
        "time to wake up",
        "good morning",
    )

    private fun normalize(text: String): String =
        text.lowercase()
            .replace(Regex("['’`]"), "")
            .replace(Regex("[^a-z\\s]"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()
}
