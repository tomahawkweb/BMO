package com.bmo.companion.data

import android.content.Context
import android.os.Build

class ServerStore(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun load(): String {
        val saved = prefs.getString(KEY, "").orEmpty().trim().trimEnd('/')
        return saved.ifBlank { defaultServerUrl() }
    }

    fun save(url: String) {
        prefs.edit().putString(KEY, url.trim().trimEnd('/')).apply()
    }

    fun loadWakeEnabled(): Boolean = prefs.getBoolean(WAKE_KEY, true)

    fun saveWakeEnabled(enabled: Boolean) {
        prefs.edit().putBoolean(WAKE_KEY, enabled).apply()
    }

    companion object {
        private const val PREFS = "bmo"
        private const val KEY = "server_url"
        private const val WAKE_KEY = "wake_enabled"
        const val EMULATOR_SERVER = "http://10.0.2.2:8788"
        const val USB_SERVER = "http://127.0.0.1:8788"
        const val DEVICE_HINT = "http://192.168.4.25:8788"

        fun defaultServerUrl(): String = if (isEmulator()) EMULATOR_SERVER else DEVICE_HINT

        fun fallbackUrls(current: String): List<String> {
            val urls = mutableListOf(current.trim().trimEnd('/'))
            if (!isEmulator()) {
                if (USB_SERVER !in urls) urls.add(USB_SERVER)
                if (DEVICE_HINT !in urls) urls.add(DEVICE_HINT)
            }
            return urls.filter { it.isNotBlank() }
        }

        fun isEmulator(): Boolean {
            val fingerprint = Build.FINGERPRINT
            return fingerprint.startsWith("generic") ||
                fingerprint.startsWith("unknown") ||
                Build.MODEL.contains("google_sdk", ignoreCase = true) ||
                Build.MODEL.contains("Emulator", ignoreCase = true) ||
                Build.MODEL.contains("Android SDK built for", ignoreCase = true) ||
                Build.MANUFACTURER.contains("Genymotion", ignoreCase = true) ||
                (Build.BRAND.startsWith("generic") && Build.DEVICE.startsWith("generic")) ||
                Build.PRODUCT.contains("sdk", ignoreCase = true) ||
                Build.HARDWARE.contains("ranchu") ||
                Build.HARDWARE.contains("goldfish")
        }
    }
}
