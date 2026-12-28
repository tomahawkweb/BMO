package com.bmo.companion

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.ui.graphics.Color
import androidx.core.content.ContextCompat
import com.bmo.companion.ui.CompanionScreen

class MainActivity : ComponentActivity() {
    private val viewModel: CompanionViewModel by viewModels()
    private var pendingTalk = false
    private val permission = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        viewModel.onMicPermission(granted)
        if (granted && pendingTalk) {
            viewModel.startTalk()
        }
        pendingTalk = false
        ensureLocationPermission()
    }
    private val locationPermission = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) {
        com.bmo.companion.data.DeviceLocation.refresh(this)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ensureMicPermission(startTalkAfter = false)
        ensureLocationPermission()
        maybeReciteQuotes(intent)
        maybeReciteChristmas(intent)
        maybeAskText(intent)
        applyPreview(intent)
        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    primary = Color(0xFFF0C419),
                    background = Color(0xFF2BB8A8),
                    surface = Color(0xFF1B6B62),
                ),
            ) {
                CompanionScreen(
                    viewModel = viewModel,
                    onTalk = { beginTalk() },
                )
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        maybeReciteQuotes(intent)
        maybeReciteChristmas(intent)
        maybeAskText(intent)
        applyPreview(intent)
    }

    override fun onStop() {
        super.onStop()
        viewModel.onBackground()
    }

    override fun onStart() {
        super.onStart()
        com.bmo.companion.data.DeviceLocation.refresh(this)
        viewModel.onForeground()
    }

    private fun applyPreview(intent: Intent?) {
        if (intent == null) return
        if (intent.getBooleanExtra(EXTRA_PREVIEW_CLEAR, false)) {
            viewModel.previewFace(null)
            intent.removeExtra(EXTRA_PREVIEW_CLEAR)
        }
        intent.getStringExtra(EXTRA_PREVIEW_FACE)?.let { name ->
            viewModel.previewFace(name)
            intent.removeExtra(EXTRA_PREVIEW_FACE)
        }
        intent.getStringExtra(EXTRA_PREVIEW_EVENT)?.let { event ->
            viewModel.previewEvent(event)
            intent.removeExtra(EXTRA_PREVIEW_EVENT)
        }
    }

    private fun maybeReciteQuotes(intent: Intent?) {
        if (intent?.getBooleanExtra(EXTRA_RECITE_QUOTES, false) == true) {
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            viewModel.reciteQuotes()
            intent.removeExtra(EXTRA_RECITE_QUOTES)
        }
    }

    private fun maybeReciteChristmas(intent: Intent?) {
        if (intent?.getBooleanExtra(EXTRA_RECITE_CHRISTMAS, false) == true) {
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            viewModel.reciteChristmas()
            intent.removeExtra(EXTRA_RECITE_CHRISTMAS)
        }
    }

    private fun maybeAskText(intent: Intent?) {
        val spoken = intent?.getStringExtra(EXTRA_ASK_TEXT)?.trim().orEmpty()
        if (spoken.isNotEmpty()) {
            viewModel.askFromDebug(spoken)
            intent?.removeExtra(EXTRA_ASK_TEXT)
        }
    }

    companion object {
        const val EXTRA_RECITE_QUOTES = "recite_quotes"
        const val EXTRA_RECITE_CHRISTMAS = "recite_christmas"
        const val EXTRA_ASK_TEXT = "ask_text"
        const val EXTRA_PREVIEW_FACE = "preview_face"
        const val EXTRA_PREVIEW_EVENT = "preview_event"
        const val EXTRA_PREVIEW_CLEAR = "preview_clear"
    }

    private fun beginTalk() {
        val granted = ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        if (granted) {
            viewModel.onMicPermission(true)
            viewModel.startTalk()
        } else {
            pendingTalk = true
            permission.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    private fun ensureMicPermission(startTalkAfter: Boolean) {
        val granted = ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        if (granted) {
            viewModel.onMicPermission(true)
        } else {
            pendingTalk = startTalkAfter
            permission.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    private fun ensureLocationPermission() {
        if (com.bmo.companion.data.DeviceLocation.hasPermission(this)) {
            com.bmo.companion.data.DeviceLocation.refresh(this)
            return
        }
        locationPermission.launch(
            arrayOf(
                Manifest.permission.ACCESS_COARSE_LOCATION,
                Manifest.permission.ACCESS_FINE_LOCATION,
            ),
        )
    }
}
