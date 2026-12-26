package com.bmo.companion.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.window.layout.FoldingFeature
import androidx.window.layout.WindowInfoTracker
import androidx.window.layout.WindowLayoutInfo
import com.bmo.companion.CompanionUi
import com.bmo.companion.CompanionViewModel
import com.bmo.companion.character.BmoBody
import com.bmo.companion.character.BmoCharacterView
import com.bmo.companion.character.bmoLayout
import com.bmo.companion.data.CompanionSettings
import android.app.Activity
import androidx.compose.runtime.LaunchedEffect

private val Ink = Color(0xFF12332F)
private val Panel = Color(0xFF1B6B62)
private val Copper = Color(0xFFF0C419)
private val Cream = Color(0xFFF4F7F2)
private val Mute = Color(0xFFD4EDC4)
private val BodyDeep = Color(0xFF1F8F84)

@Composable
fun CompanionScreen(
    viewModel: CompanionViewModel,
    onTalk: () -> Unit,
) {
    val ui by viewModel.ui.collectAsState()
    val character by viewModel.character.snapshot.collectAsState()
    val previewFace by viewModel.previewFace.collectAsState()
    val activity = LocalContext.current as? Activity
    var layoutInfo by remember { mutableStateOf(WindowLayoutInfo(emptyList())) }
    LaunchedEffect(activity) {
        val host = activity ?: return@LaunchedEffect
        WindowInfoTracker.getOrCreate(host).windowLayoutInfo(host).collect { layoutInfo = it }
    }
    val folding = layoutInfo.displayFeatures.filterIsInstance<FoldingFeature>().firstOrNull()
    val spanned = folding != null && (
        folding.state == FoldingFeature.State.FLAT ||
            folding.state == FoldingFeature.State.HALF_OPENED
        )
    val density = LocalDensity.current
    val verticalFold = folding?.takeIf {
        it.orientation == FoldingFeature.Orientation.VERTICAL
    }

    BoxWithConstraints(
        modifier = Modifier
            .fillMaxSize()
            .background(BmoBody)
            .windowInsetsPadding(WindowInsets.displayCutout),
    ) {
        val wide = spanned || maxWidth >= 700.dp
        val hingeStart = verticalFold?.let { with(density) { it.bounds.left.toDp() } }
        val hingeEnd = verticalFold?.let { with(density) { it.bounds.right.toDp() } }
        val hingeGap = if (hingeStart != null && hingeEnd != null) {
            (hingeEnd - hingeStart).coerceAtLeast(0.dp)
        } else {
            18.dp
        }

        if (wide && hingeStart != null && hingeEnd != null && hingeStart > 0.dp) {
            Row(Modifier.fillMaxSize()) {
                CharacterPane(
                    ui = ui,
                    status = previewFace ?: character.status,
                    snapshot = character,
                    previewFace = previewFace,
                    onTalk = onTalk,
                    onSettings = viewModel::toggleSettings,
                    onRetry = viewModel::connect,
                    onQuotes = {
                        if (ui.quoting) viewModel.stopQuotes() else viewModel.reciteQuotes()
                    },
                    modifier = Modifier
                        .width(hingeStart)
                        .fillMaxHeight(),
                )
                Box(
                    Modifier
                        .width(hingeGap)
                        .fillMaxHeight()
                        .background(BodyDeep),
                )
                Box(
                    Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .background(BmoBody),
                )
            }
        } else if (wide) {
            Row(Modifier.fillMaxSize()) {
                CharacterPane(
                    ui = ui,
                    status = previewFace ?: character.status,
                    snapshot = character,
                    previewFace = previewFace,
                    onTalk = onTalk,
                    onSettings = viewModel::toggleSettings,
                    onRetry = viewModel::connect,
                    onQuotes = {
                        if (ui.quoting) viewModel.stopQuotes() else viewModel.reciteQuotes()
                    },
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxHeight(),
                )
                Box(
                    Modifier
                        .width(hingeGap)
                        .fillMaxHeight()
                        .background(BodyDeep),
                )
                Box(
                    Modifier
                        .weight(1f)
                        .fillMaxHeight()
                        .background(BmoBody),
                )
            }
        } else {
            CharacterPane(
                ui = ui,
                status = previewFace ?: character.status,
                snapshot = character,
                previewFace = previewFace,
                onTalk = onTalk,
                onSettings = viewModel::toggleSettings,
                onRetry = viewModel::connect,
                onQuotes = {
                    if (ui.quoting) viewModel.stopQuotes() else viewModel.reciteQuotes()
                },
                modifier = Modifier.fillMaxSize(),
            )
        }
        if (ui.showSettings) {
            if (wide && hingeEnd != null) {
                Row(Modifier.fillMaxSize()) {
                    Spacer(Modifier.width(hingeEnd))
                    SettingsPane(
                        settings = ui.settings,
                        wakeEnabled = ui.wakeEnabled,
                        quoting = ui.quoting,
                        onQuotes = {
                            if (ui.quoting) viewModel.stopQuotes() else viewModel.reciteQuotes()
                        },
                        onSave = viewModel::saveSettings,
                        onClose = viewModel::toggleSettings,
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxHeight(),
                    )
                }
            } else {
                SettingsPane(
                    settings = ui.settings,
                    wakeEnabled = ui.wakeEnabled,
                    quoting = ui.quoting,
                    onQuotes = {
                        if (ui.quoting) viewModel.stopQuotes() else viewModel.reciteQuotes()
                    },
                    onSave = viewModel::saveSettings,
                    onClose = viewModel::toggleSettings,
                )
            }
        }
    }
}

@Composable
private fun CharacterPane(
    ui: CompanionUi,
    status: String,
    snapshot: com.bmo.companion.character.CharacterSnapshot,
    previewFace: String? = null,
    onTalk: () -> Unit,
    onSettings: () -> Unit,
    onRetry: () -> Unit,
    onQuotes: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val density = LocalDensity.current
    BoxWithConstraints(modifier.background(BmoBody)) {
        BmoCharacterView(snapshot, Modifier.fillMaxSize(), previewFace)
        Text(
            status,
            color = Ink,
            fontSize = 13.sp,
            modifier = Modifier
                .align(Alignment.TopCenter)
                .padding(top = 8.dp),
        )
        if (ui.quoting && ui.notice.isNotBlank()) {
            Text(
                ui.notice,
                color = Ink,
                fontSize = 16.sp,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(bottom = 20.dp, start = 24.dp, end = 24.dp),
            )
        }
        Row(
            modifier = Modifier
                .align(Alignment.TopEnd)
                .padding(top = 4.dp, end = 8.dp),
        ) {
            if (!ui.connected) {
                TextButton(onClick = onRetry) {
                    Text("Retry", color = Ink)
                }
            }
            TextButton(onClick = onQuotes) {
                Text(if (ui.quoting) "Stop quotes" else "Say quotes", color = Ink)
            }
            TextButton(onClick = onSettings) {
                Text("Settings", color = Ink)
            }
        }
        if (ui.error.isNotBlank()) {
            Text(
                ui.error,
                color = Color(0xFFE07A5F),
                fontSize = 13.sp,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .padding(bottom = 16.dp),
            )
        }
        val layout = bmoLayout(
            with(density) { maxWidth.toPx() },
            with(density) { maxHeight.toPx() },
        )
        val buttonSize = with(density) { (layout.redRadius * 2.3f).toDp() }
        val buttonOffsetX = with(density) { (layout.redCenterX - layout.redRadius * 1.15f).toDp() }
        val buttonOffsetY = with(density) { (layout.redCenterY - layout.redRadius * 1.15f).toDp() }
        Box(
            modifier = Modifier
                .offset(x = buttonOffsetX, y = buttonOffsetY)
                .size(buttonSize)
                .clip(CircleShape)
                .semantics { contentDescription = "Ask BMO" }
                .clickable(onClick = onTalk),
        )
    }
}

@Composable
private fun SettingsPane(
    settings: CompanionSettings,
    wakeEnabled: Boolean,
    quoting: Boolean,
    onQuotes: () -> Unit,
    onSave: (CompanionSettings, Boolean) -> Unit,
    onClose: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var draft by remember { mutableStateOf(settings) }
    var wakeDraft by remember { mutableStateOf(wakeEnabled) }
    Box(
        modifier
            .fillMaxSize()
            .background(Color(0xCC1B6B62))
            .padding(20.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .fillMaxHeight(0.92f)
                .clip(RoundedCornerShape(20.dp))
                .background(Panel)
                .padding(18.dp),
        ) {
            Text("Settings", color = Cream, fontSize = 20.sp)
            Spacer(Modifier.height(12.dp))
            Column(
                Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState()),
            ) {
                OutlinedTextField(
                    value = draft.serverUrl,
                    onValueChange = { draft = draft.copy(serverUrl = it) },
                    label = { Text("Local service") },
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Listen for Hey BMO", color = Cream, modifier = Modifier.weight(1f))
                    Switch(
                        checked = wakeDraft,
                        onCheckedChange = { wakeDraft = it },
                    )
                }
                OutlinedTextField(
                    value = draft.userName,
                    onValueChange = { draft = draft.copy(userName = it) },
                    label = { Text("Your name") },
                    modifier = Modifier.fillMaxWidth(),
                )
                Text("Speaking speed ${"%.1f".format(draft.speakingSpeed)}", color = Mute)
                Slider(
                    value = draft.speakingSpeed,
                    onValueChange = { draft = draft.copy(speakingSpeed = it) },
                    valueRange = 0.6f..1.6f,
                )
                Text("Volume ${"%.1f".format(draft.volume)}", color = Mute)
                Slider(
                    value = draft.volume,
                    onValueChange = { draft = draft.copy(volume = it) },
                    valueRange = 0f..1f,
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Memory", color = Cream, modifier = Modifier.weight(1f))
                    Switch(
                        checked = draft.memoryEnabled,
                        onCheckedChange = { draft = draft.copy(memoryEnabled = it) },
                    )
                }
                TextButton(onClick = onQuotes) {
                    Text(if (quoting) "Stop quotes" else "Say quotes", color = Copper)
                }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                TextButton(onClick = onClose) { Text("Close", color = Mute) }
                Button(onClick = { onSave(draft, wakeDraft) }, colors = ButtonDefaults.buttonColors(containerColor = Copper)) {
                    Text("Save", color = Ink)
                }
            }
        }
    }
}
