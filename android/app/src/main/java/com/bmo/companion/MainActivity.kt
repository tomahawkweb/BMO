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
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ensureMicPermission(startTalkAfter = false)
        maybeReciteQuotes(intent)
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
    }

    override fun onStop() {
        super.onStop()
        viewModel.onBackground()
    }

    override fun onStart() {
        super.onStart()
        viewModel.onForeground()
    }

    private fun maybeReciteQuotes(intent: Intent?) {
        if (intent?.getBooleanExtra(EXTRA_RECITE_QUOTES, false) == true) {
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            viewModel.reciteQuotes()
            intent.removeExtra(EXTRA_RECITE_QUOTES)
        }
    }

    companion object {
        const val EXTRA_RECITE_QUOTES = "recite_quotes"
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
}
