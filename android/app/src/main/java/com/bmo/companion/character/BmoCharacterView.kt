package com.bmo.companion.character

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Fill
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.withTransform

internal val BmoBody = Color(0xFF2BB8A8)
internal val BmoFace = Color(0xFFC9E4C3)
private val FaceLine = Color(0xFF1A3D38)
private val Ink = Color(0xFF111111)
private val Speaker = Color(0xFF1B6B62)
private val Led = Color(0xFF2F6FDB)
private val LedListen = Color(0xFF5B93F0)
private val Dpad = Color(0xFFF0C419)
private val Triangle = Color(0xFF7EC8E3)
private val Pill = Color(0xFF1E4F96)
private val ButtonRed = Color(0xFFE23B3B)
private val ButtonGreen = Color(0xFF7BC67A)
private val ButtonEdge = Color(0xFF163832)
private val MouthFill = Color(0xFF1F4A38)
private val Tongue = Color(0xFFC5D36A)
private val Teeth = Color(0xFFF4F7F2)
private val Blush = Color(0xFF9FCB8C)
private val Tear = Color(0xFF7ED9A8)

internal data class BmoLayout(
    val left: Float,
    val top: Float,
    val bodyW: Float,
    val bodyH: Float,
) {
    val redCenterX: Float get() = left + bodyW * 0.64f
    val redCenterY: Float get() = top + bodyH * 0.78f
    val redRadius: Float get() = bodyW * 0.084f
}

internal fun bmoLayout(width: Float, height: Float): BmoLayout {
    val maxW = width
    val maxH = height
    var bodyH = maxH
    var bodyW = bodyH * 0.74f
    if (bodyW > maxW) {
        bodyW = maxW
        bodyH = bodyW / 0.74f
    }
    return BmoLayout(
        left = (width - bodyW) / 2f,
        top = (height - bodyH) / 2f,
        bodyW = bodyW,
        bodyH = bodyH,
    )
}

@Composable
fun BmoCharacterView(
    snapshot: CharacterSnapshot,
    modifier: Modifier = Modifier,
    previewFace: String? = null,
) {
    val motion = rememberInfiniteTransition(label = "bmo")
    val breath by motion.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(2400, easing = LinearEasing), RepeatMode.Reverse),
        label = "breath",
    )
    val blink by motion.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(3400, easing = LinearEasing), RepeatMode.Restart),
        label = "blink",
    )
    val musicBeat by motion.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(MUSIC_FACE_CYCLE_MS, easing = LinearEasing), RepeatMode.Restart),
        label = "musicBeat",
    )
    val talking = snapshot.state == BmoState.Speaking
    val target = if (talking) {
        visemePose(snapshot.viseme, snapshot.speechEnergy, snapshot.mood)
    } else {
        MouthPose(width = 0.16f, height = 0.04f, round = 0.1f, open = 0f)
    }
    val mouthWidth by animateFloatAsState(target.width, tween(80), label = "mouthWidth")
    val mouthHeight by animateFloatAsState(target.height, tween(80), label = "mouthHeight")
    val mouthRound by animateFloatAsState(target.round, tween(80), label = "mouthRound")
    val mouthOpen by animateFloatAsState(target.open, tween(80), label = "mouthOpen")
    val context = LocalContext.current
    val faces = remember { BmoFaceLibrary.load(context) }

    Canvas(modifier = modifier.fillMaxSize()) {
        drawBmo(
            snapshot,
            breath,
            blink,
            MouthPose(mouthWidth, mouthHeight, mouthRound, mouthOpen),
            faces,
            previewFace,
            musicFaceBlend(musicBeat),
        )
    }
}

private fun DrawScope.drawBmo(
    snapshot: CharacterSnapshot,
    breath: Float,
    blink: Float,
    mouth: MouthPose,
    faces: BmoFaceLibrary,
    previewFace: String? = null,
    musicBlend: MusicFaceBlend = MusicFaceBlend("Rosto-01", "Rosto-01", 0f),
) {
    drawRect(BmoBody)

    val layout = bmoLayout(size.width, size.height)
    val bodyH = layout.bodyH
    val bodyW = layout.bodyW
    val left = layout.left
    val top = layout.top
    val bob = when {
        snapshot.state == BmoState.Sleeping -> bodyH * 0.006f
        snapshot.state == BmoState.Happy ||
            snapshot.state == BmoState.Love ||
            snapshot.state == BmoState.Playful ||
            snapshot.state == BmoState.Smug ||
            snapshot.face == BmoCue.JokeAfter -> -bodyH * 0.008f * breath
        snapshot.musicPlaying && snapshot.state == BmoState.Idle -> -bodyH * 0.012f * breath
        else -> -bodyH * 0.004f * breath
    }

    val faceW = bodyW * 0.86f
    val faceH = faceW * 0.58f
    val faceLeft = left + (bodyW - faceW) / 2f
    val faceTop = top + bodyH * 0.085f + bob
    val faceRadius = faceW * 0.08f

    drawRoundRect(
        color = FaceLine,
        topLeft = Offset(faceLeft - faceW * 0.012f, faceTop - faceW * 0.012f),
        size = Size(faceW + faceW * 0.024f, faceH + faceW * 0.024f),
        cornerRadius = CornerRadius(faceRadius * 1.15f, faceRadius * 1.15f),
    )
    drawRoundRect(
        color = BmoFace,
        topLeft = Offset(faceLeft, faceTop),
        size = Size(faceW, faceH),
        cornerRadius = CornerRadius(faceRadius, faceRadius),
    )

    drawFace(snapshot, faceLeft, faceTop, faceW, faceH, faceRadius, blink, mouth, faces, previewFace, musicBlend)

    val speakerW = bodyW * 0.36f
    val speakerH = bodyH * 0.030f
    val speakerLeft = left + bodyW * 0.21f
    val speakerTop = faceTop + faceH + bodyH * 0.055f
    drawRoundRect(
        color = Speaker,
        topLeft = Offset(speakerLeft, speakerTop),
        size = Size(speakerW, speakerH),
        cornerRadius = CornerRadius(speakerH / 2f, speakerH / 2f),
    )

    val ledAlpha = when (snapshot.state) {
        BmoState.Sleeping -> 0.28f
        BmoState.Listening, BmoState.Speaking, BmoState.Error, BmoState.Angry, BmoState.Surprised -> 0.45f + 0.55f * breath
        else -> 1f
    }
    val ledColor = if (snapshot.state == BmoState.Listening) LedListen else Led
    drawCircle(
        color = ButtonEdge,
        radius = bodyW * 0.042f,
        center = Offset(left + bodyW * 0.72f, speakerTop + speakerH / 2f),
    )
    drawCircle(
        color = ledColor.copy(alpha = ledAlpha),
        radius = bodyW * 0.033f,
        center = Offset(left + bodyW * 0.72f, speakerTop + speakerH / 2f),
    )

    drawControls(left, top, bodyW, bodyH)
}

private fun DrawScope.drawFace(
    snapshot: CharacterSnapshot,
    faceLeft: Float,
    faceTop: Float,
    faceW: Float,
    faceH: Float,
    faceRadius: Float,
    blink: Float,
    mouth: MouthPose,
    faces: BmoFaceLibrary,
    previewFace: String? = null,
    musicBlend: MusicFaceBlend = MusicFaceBlend("Rosto-01", "Rosto-01", 0f),
) {
    val dest = Rect(faceLeft, faceTop, faceLeft + faceW, faceTop + faceH)
    val preview = previewFace?.let { faces.doc(it) }
    if (preview != null) {
        drawSvgFace(
            doc = preview,
            dest = dest,
            blink = 0f,
            cornerRadius = faceRadius,
        )
        return
    }
    val musicIdle = snapshot.musicPlaying && snapshot.state == BmoState.Idle && snapshot.face != BmoCue.JokeAfter
    val face = faces.doc(faceNameFor(snapshot, musicBlend.from))
    if (face != null) {
        val talking = snapshot.state == BmoState.Speaking
        val blinkAmount = if (snapshot.state == BmoState.Listening) 0f else blink
        if (musicIdle && musicBlend.amount > 0f) {
            val next = faces.doc(musicBlend.to)
            drawSvgFace(
                doc = face,
                dest = dest,
                blink = 0f,
                cornerRadius = faceRadius,
                alpha = 1f - musicBlend.amount,
            )
            if (next != null) {
                drawSvgFace(
                    doc = next,
                    dest = dest,
                    blink = 0f,
                    cornerRadius = faceRadius,
                    alpha = musicBlend.amount,
                )
            }
        } else {
            drawSvgFace(
                doc = face,
                dest = dest,
                blink = blinkAmount,
                hideMouth = talking && mouth.open >= 0.16f,
                cornerRadius = faceRadius,
            )
        }
        if (talking && mouth.open >= 0.16f) {
            val mouthDoc = faces.doc(talkingMouthName(snapshot.viseme, snapshot.mood))
            if (mouthDoc != null) {
                val scaleY = (0.62f + mouth.open * 0.46f).coerceIn(0.62f, 1.08f)
                val pivot = Offset(dest.center.x, dest.top + dest.height * 0.70f)
                withTransform({
                    scale(scaleX = 1f, scaleY = scaleY, pivot = pivot)
                }) {
                    drawSvgFace(
                        mouthDoc,
                        dest,
                        blink = 0f,
                        mouthOnly = true,
                        cornerRadius = faceRadius,
                    )
                }
            }
        }
        return
    }
    val cx = faceLeft + faceW / 2f
    val eyeY = faceTop + faceH * 0.40f
    val mouthY = faceTop + faceH * 0.68f
    val eyeGap = faceW * 0.22f
    if (snapshot.face == BmoCue.JokeThink && snapshot.state != BmoState.Speaking) {
        drawJokeThinkFace(cx, eyeY, mouthY, eyeGap, faceW, faceH)
        return
    }
    if (snapshot.face == BmoCue.JokeAfter && snapshot.state != BmoState.Speaking) {
        drawJokeAfterFace(cx, eyeY, mouthY, eyeGap, faceW, faceH)
        return
    }
    if (snapshot.state == BmoState.Thinking) {
        drawThinkingFace(cx, eyeY, mouthY, eyeGap, faceW, faceH)
        return
    }
    if (snapshot.state == BmoState.Listening) {
        drawListeningFace(cx, eyeY, mouthY, eyeGap, faceW, faceH, blink)
        return
    }
    if (snapshot.state == BmoState.Confused) {
        drawConfusedFace(cx, eyeY, mouthY, eyeGap, faceW, faceH)
        return
    }
    if (snapshot.state == BmoState.Surprised) {
        drawOpenEye(cx - eyeGap, eyeY, faceW, 1f, snapshot.state)
        drawOpenEye(cx + eyeGap, eyeY, faceW, 1f, snapshot.state)
        drawOpenMouth(cx, mouthY, faceW * 0.12f, faceH * 0.16f, round = 0.95f, wavy = false)
        return
    }
    if (snapshot.state == BmoState.Love) {
        drawClosedEye(cx - eyeGap, eyeY, faceW)
        drawClosedEye(cx + eyeGap, eyeY, faceW)
        drawCurveMouth(cx, mouthY, faceW * 0.16f, faceW * 0.018f, smile = true)
        return
    }
    if (snapshot.state == BmoState.Playful) {
        drawOpenEye(cx - eyeGap, eyeY, faceW, 1f, snapshot.state)
        drawOpenEye(cx + eyeGap, eyeY, faceW, 1f, snapshot.state)
        drawCurveMouth(cx, mouthY, faceW * 0.16f, faceW * 0.018f, smile = true)
        drawOval(
            color = Tongue,
            topLeft = Offset(cx - faceW * 0.03f, mouthY + faceH * 0.02f),
            size = Size(faceW * 0.06f, faceH * 0.10f),
        )
        return
    }
    if (snapshot.state == BmoState.Angry) {
        drawBrow(cx - eyeGap, eyeY - faceH * 0.16f, faceW, tilt = 1f)
        drawBrow(cx + eyeGap, eyeY - faceH * 0.16f, faceW, tilt = -1f)
        drawOpenEye(cx - eyeGap, eyeY, faceW, 1f, snapshot.state)
        drawOpenEye(cx + eyeGap, eyeY, faceW, 1f, snapshot.state)
        drawCurveMouth(cx, mouthY + faceH * 0.02f, faceW * 0.16f, faceW * 0.018f, smile = false)
        return
    }

    val talking = snapshot.state == BmoState.Speaking
    val mood = if (talking) snapshot.mood else snapshot.state
    val eyeOpen = eyeOpenAmount(snapshot.state, blink)
    val closedHappy = mood == BmoState.Happy || snapshot.state == BmoState.Sleeping

    if (closedHappy && snapshot.state != BmoState.Waking) {
        drawClosedEye(cx - eyeGap, eyeY, faceW)
        drawClosedEye(cx + eyeGap, eyeY, faceW)
    } else if (mood == BmoState.Confused) {
        drawWorriedEye(cx - eyeGap, eyeY, faceW, eyeOpen)
        drawWorriedEye(cx + eyeGap, eyeY, faceW, eyeOpen)
    } else {
        drawOpenEye(cx - eyeGap, eyeY, faceW, eyeOpen, snapshot.state)
        drawOpenEye(cx + eyeGap, eyeY, faceW, eyeOpen, snapshot.state)
    }

    if (mood == BmoState.Confused) {
        drawBrow(cx - eyeGap, eyeY - faceH * 0.16f, faceW, tilt = -1f)
        drawBrow(cx + eyeGap, eyeY - faceH * 0.16f, faceW, tilt = 1f)
    }
    if (mood == BmoState.Sad) {
        drawBrow(cx - eyeGap, eyeY - faceH * 0.15f, faceW, tilt = 1f)
        drawBrow(cx + eyeGap, eyeY - faceH * 0.15f, faceW, tilt = -1f)
    }
    if (snapshot.state == BmoState.Error) {
        drawAngryBrow(cx - eyeGap, eyeY - faceH * 0.18f, faceW, left = true)
        drawAngryBrow(cx + eyeGap, eyeY - faceH * 0.18f, faceW, left = false)
    }

    if (talking) {
        drawTalkMouth(cx, mouthY, faceW, faceH, mouth, mood)
    } else {
        drawRestMouth(cx, mouthY, faceW, faceH, snapshot.state)
    }
}

private fun DrawScope.drawJokeThinkFace(
    cx: Float,
    eyeY: Float,
    mouthY: Float,
    eyeGap: Float,
    faceW: Float,
    faceH: Float,
) {
    val lidW = faceW * 0.13f
    val eyeR = faceW * 0.038f
    val look = faceW * 0.018f
    for (side in listOf(-1f, 1f)) {
        val x = cx + side * eyeGap
        drawLine(
            color = Ink,
            start = Offset(x - lidW / 2f, eyeY - faceH * 0.07f),
            end = Offset(x + lidW / 2f, eyeY - faceH * 0.07f),
            strokeWidth = faceW * 0.018f,
            cap = StrokeCap.Round,
        )
        drawCircle(
            color = Ink,
            radius = eyeR,
            center = Offset(x + look, eyeY + faceH * 0.01f),
        )
    }
    val mouth = Path().apply {
        moveTo(cx - faceW * 0.10f, mouthY + faceH * 0.02f)
        quadraticTo(cx - faceW * 0.01f, mouthY + faceH * 0.10f, cx + faceW * 0.08f, mouthY - faceH * 0.01f)
        quadraticTo(cx + faceW * 0.13f, mouthY - faceH * 0.08f, cx + faceW * 0.10f, mouthY + faceH * 0.04f)
    }
    drawPath(
        path = mouth,
        color = Ink,
        style = Stroke(width = faceW * 0.018f, cap = StrokeCap.Round, join = StrokeJoin.Round),
    )
}

private fun DrawScope.drawJokeAfterFace(
    cx: Float,
    eyeY: Float,
    mouthY: Float,
    eyeGap: Float,
    faceW: Float,
    faceH: Float,
) {
    val eyeW = faceW * 0.055f
    val eyeH = faceW * 0.072f
    drawOval(
        color = Blush,
        topLeft = Offset(cx - eyeGap - faceW * 0.16f, eyeY + faceH * 0.10f),
        size = Size(faceW * 0.12f, faceH * 0.12f),
    )
    drawOval(
        color = Blush,
        topLeft = Offset(cx + eyeGap + faceW * 0.04f, eyeY + faceH * 0.10f),
        size = Size(faceW * 0.12f, faceH * 0.12f),
    )
    drawOval(
        color = Ink,
        topLeft = Offset(cx - eyeGap - eyeW / 2f, eyeY - eyeH / 2f),
        size = Size(eyeW, eyeH),
    )
    drawOval(
        color = Ink,
        topLeft = Offset(cx + eyeGap - eyeW / 2f, eyeY - eyeH / 2f),
        size = Size(eyeW, eyeH),
    )
    val smileW = faceW * 0.18f
    drawCurveMouth(cx, mouthY, smileW, faceW * 0.018f, smile = true)
    val cheek = faceW * 0.018f
    drawLine(
        color = Ink,
        start = Offset(cx - smileW / 2f, mouthY - faceH * 0.04f),
        end = Offset(cx - smileW / 2f - faceW * 0.012f, mouthY + faceH * 0.05f),
        strokeWidth = cheek,
        cap = StrokeCap.Round,
    )
    drawLine(
        color = Ink,
        start = Offset(cx + smileW / 2f, mouthY - faceH * 0.04f),
        end = Offset(cx + smileW / 2f + faceW * 0.012f, mouthY + faceH * 0.05f),
        strokeWidth = cheek,
        cap = StrokeCap.Round,
    )
}

private fun DrawScope.drawOpenEye(
    x: Float,
    y: Float,
    faceW: Float,
    open: Float,
    state: BmoState,
) {
    val eyeW = faceW * if (state == BmoState.Listening) 0.078f else 0.070f
    val eyeH = faceW * 0.092f * open.coerceAtLeast(0.10f)
    if (state == BmoState.Confused) {
        drawOval(
            color = Ink,
            topLeft = Offset(x - eyeW * 0.55f, y - eyeH * 0.28f),
            size = Size(eyeW * 1.15f, eyeH * 0.55f),
        )
        return
    }
    drawOval(
        color = Ink,
        topLeft = Offset(x - eyeW / 2f, y - eyeH / 2f),
        size = Size(eyeW, eyeH),
    )
}

private fun DrawScope.drawClosedEye(x: Float, y: Float, faceW: Float) {
    val width = faceW * 0.09f
    val path = Path().apply {
        moveTo(x - width / 2f, y - faceW * 0.01f)
        quadraticTo(x, y + faceW * 0.045f, x + width / 2f, y - faceW * 0.01f)
    }
    drawPath(
        path = path,
        color = Ink,
        style = Stroke(width = faceW * 0.018f, cap = StrokeCap.Round, join = StrokeJoin.Round),
    )
}

private fun DrawScope.drawBrow(x: Float, y: Float, faceW: Float, tilt: Float) {
    val width = faceW * 0.10f
    drawLine(
        color = Ink,
        start = Offset(x - width / 2f, y + tilt * faceW * 0.012f),
        end = Offset(x + width / 2f, y - tilt * faceW * 0.012f),
        strokeWidth = faceW * 0.016f,
        cap = StrokeCap.Round,
    )
}

private fun DrawScope.drawThinkingFace(
    cx: Float,
    eyeY: Float,
    mouthY: Float,
    eyeGap: Float,
    faceW: Float,
    faceH: Float,
) {
    val look = faceW * 0.010f
    drawOval(
        color = Ink,
        topLeft = Offset(cx - eyeGap - faceW * 0.030f + look, eyeY - faceH * 0.12f),
        size = Size(faceW * 0.060f, faceW * 0.088f),
    )
    drawOval(
        color = Ink,
        topLeft = Offset(cx + eyeGap - faceW * 0.030f + look, eyeY - faceH * 0.12f),
        size = Size(faceW * 0.060f, faceW * 0.088f),
    )
    drawZigBrow(cx - eyeGap, eyeY + faceH * 0.08f, faceW)
    drawZigBrow(cx + eyeGap, eyeY + faceH * 0.08f, faceW)
    val mouth = Path().apply {
        moveTo(cx - faceW * 0.08f, mouthY + faceH * 0.02f)
        quadraticTo(cx - faceW * 0.03f, mouthY + faceH * 0.12f, cx + faceW * 0.01f, mouthY + faceH * 0.04f)
        quadraticTo(cx + faceW * 0.05f, mouthY - faceH * 0.02f, cx + faceW * 0.09f, mouthY + faceH * 0.06f)
    }
    drawPath(
        path = mouth,
        color = Ink,
        style = Stroke(width = faceW * 0.028f, cap = StrokeCap.Round, join = StrokeJoin.Round),
    )
}

private fun DrawScope.drawListeningFace(
    cx: Float,
    eyeY: Float,
    mouthY: Float,
    eyeGap: Float,
    faceW: Float,
    faceH: Float,
    blink: Float,
) {
    val open = if (blink > 0.96f) 0.12f else 1f
    for (side in listOf(-1f, 1f)) {
        val x = cx + side * eyeGap
        drawOpenEye(x, eyeY, faceW, open, BmoState.Listening)
        drawArcLine(x, eyeY - faceH * 0.10f, faceW * 0.08f, faceW, up = true)
        drawArcLine(x, eyeY + faceH * 0.10f, faceW * 0.07f, faceW, up = false)
    }
    drawCurveMouth(cx, mouthY, faceW * 0.18f, faceW * 0.018f, smile = true)
}

private fun DrawScope.drawConfusedFace(
    cx: Float,
    eyeY: Float,
    mouthY: Float,
    eyeGap: Float,
    faceW: Float,
    faceH: Float,
) {
    drawBrow(cx - eyeGap, eyeY - faceH * 0.16f, faceW, tilt = -1f)
    drawBrow(cx + eyeGap, eyeY - faceH * 0.16f, faceW, tilt = 1f)
    drawWorriedEye(cx - eyeGap, eyeY, faceW, 1f)
    drawWorriedEye(cx + eyeGap, eyeY, faceW, 1f)
    drawOpenMouth(cx, mouthY, faceW * 0.11f, faceH * 0.12f, round = 0.35f, wavy = false)
    drawArcLine(cx - faceW * 0.08f, mouthY + faceH * 0.06f, faceW * 0.05f, faceW, up = false)
    drawArcLine(cx + faceW * 0.08f, mouthY + faceH * 0.06f, faceW * 0.05f, faceW, up = false)
}

private fun DrawScope.drawRestMouth(
    x: Float,
    y: Float,
    faceW: Float,
    faceH: Float,
    state: BmoState,
) {
    val stroke = faceW * 0.018f
    when (state) {
        BmoState.Happy, BmoState.Love, BmoState.Playful -> drawCurveMouth(x, y, faceW * 0.18f, stroke, smile = true)
        BmoState.Sad, BmoState.Angry -> drawCurveMouth(x, y + faceH * 0.02f, faceW * 0.16f, stroke, smile = false)
        BmoState.Error -> drawOpenMouth(x, y, faceW * 0.20f, faceH * 0.16f, round = 0.15f, wavy = true)
        BmoState.Surprised -> drawOpenMouth(x, y, faceW * 0.12f, faceH * 0.16f, round = 0.95f, wavy = false)
        BmoState.Sleeping -> drawCurveMouth(x, y, faceW * 0.12f, stroke, smile = true)
        else -> drawCurveMouth(x, y, faceW * 0.18f, stroke, smile = true)
    }
}

private fun DrawScope.drawTalkMouth(
    x: Float,
    y: Float,
    faceW: Float,
    faceH: Float,
    pose: MouthPose,
    mood: BmoState,
) {
    if (pose.open < 0.16f) {
        val smile = mood != BmoState.Sad && mood != BmoState.Error && mood != BmoState.Angry
        drawCurveMouth(x, y, faceW * pose.width, faceW * 0.018f, smile = smile)
        return
    }
    drawOpenMouth(
        x = x,
        y = y,
        width = faceW * pose.width,
        height = faceH * pose.height,
        round = pose.round,
        wavy = mood == BmoState.Sad || mood == BmoState.Error || mood == BmoState.Angry,
    )
}

private data class MouthPose(
    val width: Float,
    val height: Float,
    val round: Float,
    val open: Float,
)

private fun visemePose(viseme: Int, energy: Float, mood: BmoState): MouthPose {
    val punch = energy.coerceIn(0f, 1f)
    val sad = mood == BmoState.Sad || mood == BmoState.Error || mood == BmoState.Angry
    return when (viseme) {
        1 -> MouthPose(width = 0.12f, height = 0.06f + punch * 0.04f, round = 0.2f, open = 0.10f + punch * 0.16f)
        2 -> MouthPose(width = 0.18f + punch * 0.03f, height = 0.16f + punch * 0.12f, round = 0.08f, open = 0.50f + punch * 0.50f)
        3 -> MouthPose(width = 0.24f + punch * 0.02f, height = 0.13f + punch * 0.10f, round = 0.05f, open = 0.55f + punch * 0.45f)
        4 -> MouthPose(width = 0.13f + punch * 0.03f, height = 0.15f + punch * 0.10f, round = 0.92f, open = 0.52f + punch * 0.48f)
        5 -> MouthPose(width = 0.19f, height = 0.10f + punch * 0.08f, round = 0.10f, open = 0.42f + punch * 0.40f)
        6 -> MouthPose(width = 0.22f + punch * 0.02f, height = 0.12f + punch * 0.09f, round = 0.12f, open = 0.42f + punch * 0.48f)
        else -> MouthPose(width = 0.17f, height = 0.07f + punch * 0.10f, round = 0.1f, open = punch * 0.62f)
    }.let { pose ->
        if (sad) pose.copy(width = pose.width * 1.06f, round = (pose.round * 0.7f).coerceAtMost(0.4f)) else pose
    }
}

private fun DrawScope.drawWorriedEye(x: Float, y: Float, faceW: Float, open: Float) {
    val eyeW = faceW * 0.058f
    val eyeH = faceW * 0.10f * open.coerceAtLeast(0.12f)
    drawOval(
        color = Ink,
        topLeft = Offset(x - eyeW / 2f, y - eyeH / 2f),
        size = Size(eyeW, eyeH),
    )
    if (open > 0.5f) {
        drawCircle(
            color = Teeth,
            radius = faceW * 0.010f,
            center = Offset(x - eyeW * 0.12f, y - eyeH * 0.18f),
        )
        drawCircle(
            color = Tear,
            radius = faceW * 0.016f,
            center = Offset(x, y + eyeH * 0.42f),
        )
    }
}

private fun DrawScope.drawAngryBrow(x: Float, y: Float, faceW: Float, left: Boolean) {
    val width = faceW * 0.12f
    val inner = if (left) 1f else -1f
    drawLine(
        color = Ink,
        start = Offset(x - width / 2f, y - inner * faceW * 0.018f),
        end = Offset(x + width / 2f, y + inner * faceW * 0.018f),
        strokeWidth = faceW * 0.018f,
        cap = StrokeCap.Round,
    )
}

private fun DrawScope.drawZigBrow(x: Float, y: Float, faceW: Float) {
    val path = Path().apply {
        moveTo(x - faceW * 0.05f, y)
        lineTo(x - faceW * 0.02f, y + faceW * 0.018f)
        lineTo(x + faceW * 0.01f, y - faceW * 0.012f)
        lineTo(x + faceW * 0.05f, y + faceW * 0.010f)
    }
    drawPath(
        path = path,
        color = Ink,
        style = Stroke(width = faceW * 0.014f, cap = StrokeCap.Round, join = StrokeJoin.Round),
    )
}

private fun DrawScope.drawArcLine(x: Float, y: Float, width: Float, faceW: Float, up: Boolean) {
    val dip = width * if (up) -0.42f else 0.42f
    val path = Path().apply {
        moveTo(x - width / 2f, y)
        quadraticTo(x, y + dip, x + width / 2f, y)
    }
    drawPath(
        path = path,
        color = Ink,
        style = Stroke(width = faceW * 0.012f, cap = StrokeCap.Round, join = StrokeJoin.Round),
    )
}

private fun DrawScope.drawCurveMouth(
    x: Float,
    y: Float,
    width: Float,
    stroke: Float,
    smile: Boolean,
) {
    val dip = width * if (smile) 0.38f else -0.34f
    val path = Path().apply {
        moveTo(x - width / 2f, y)
        quadraticTo(x, y + dip, x + width / 2f, y)
    }
    drawPath(
        path = path,
        color = Ink,
        style = Stroke(width = stroke, cap = StrokeCap.Round, join = StrokeJoin.Round),
    )
}

private fun DrawScope.drawOpenMouth(
    x: Float,
    y: Float,
    width: Float,
    height: Float,
    round: Float = 0.08f,
    wavy: Boolean = false,
) {
    val top = y - height * (0.18f + round * 0.22f)
    val bottom = y + height * (0.82f - round * 0.08f)
    val path = Path().apply {
        if (round > 0.55f) {
            addOval(
                Rect(
                    left = x - width / 2f,
                    top = top,
                    right = x + width / 2f,
                    bottom = bottom,
                ),
            )
        } else {
            moveTo(x - width / 2f, y - height * 0.12f)
            quadraticTo(x - width / 2f, bottom, x, bottom)
            if (wavy) {
                quadraticTo(x + width * 0.18f, bottom - height * 0.18f, x + width / 2f, y + height * 0.42f)
            } else {
                quadraticTo(x + width / 2f, bottom, x + width / 2f, y - height * 0.12f)
            }
            quadraticTo(x, top, x - width / 2f, y - height * 0.12f)
            close()
        }
    }
    drawPath(path, MouthFill, style = Fill)
    drawPath(path, Ink, style = Stroke(width = (width * 0.08f).coerceAtLeast(2.4f), cap = StrokeCap.Round, join = StrokeJoin.Round))
    if (round < 0.55f) {
        drawRoundRect(
            color = Teeth,
            topLeft = Offset(x - width * 0.38f, y - height * 0.16f),
            size = Size(width * 0.76f, height * 0.20f),
            cornerRadius = CornerRadius(height * 0.06f, height * 0.06f),
        )
        drawOval(
            color = Tongue,
            topLeft = Offset(x - width * 0.28f, y + height * 0.38f),
            size = Size(width * 0.56f, height * 0.36f),
        )
    }
}

private fun DrawScope.drawControls(left: Float, top: Float, bodyW: Float, bodyH: Float) {
    val dpadCx = left + bodyW * 0.30f
    val dpadCy = top + bodyH * 0.64f
    val arm = bodyW * 0.060f
    val thick = bodyW * 0.052f
    drawRoundRect(
        color = ButtonEdge,
        topLeft = Offset(dpadCx - thick / 2f - 2f, dpadCy - arm - thick / 2f - 2f),
        size = Size(thick + 4f, arm * 2f + thick + 4f),
        cornerRadius = CornerRadius(thick * 0.28f, thick * 0.28f),
    )
    drawRoundRect(
        color = ButtonEdge,
        topLeft = Offset(dpadCx - arm - thick / 2f - 2f, dpadCy - thick / 2f - 2f),
        size = Size(arm * 2f + thick + 4f, thick + 4f),
        cornerRadius = CornerRadius(thick * 0.28f, thick * 0.28f),
    )
    drawRoundRect(
        color = Dpad,
        topLeft = Offset(dpadCx - thick / 2f, dpadCy - arm - thick / 2f),
        size = Size(thick, arm * 2f + thick),
        cornerRadius = CornerRadius(thick * 0.28f, thick * 0.28f),
    )
    drawRoundRect(
        color = Dpad,
        topLeft = Offset(dpadCx - arm - thick / 2f, dpadCy - thick / 2f),
        size = Size(arm * 2f + thick, thick),
        cornerRadius = CornerRadius(thick * 0.28f, thick * 0.28f),
    )

    val triCx = left + bodyW * 0.62f
    val triCy = top + bodyH * 0.62f
    val tri = Path().apply {
        moveTo(triCx, triCy - bodyW * 0.060f)
        lineTo(triCx + bodyW * 0.060f, triCy + bodyW * 0.046f)
        lineTo(triCx - bodyW * 0.060f, triCy + bodyW * 0.046f)
        close()
    }
    drawPath(tri, ButtonEdge, style = Stroke(width = bodyW * 0.013f, join = StrokeJoin.Round))
    drawPath(tri, Triangle)

    val pillW = bodyW * 0.14f
    val pillH = bodyH * 0.030f
    val pillY = top + bodyH * 0.80f
    drawRoundRect(
        color = Pill,
        topLeft = Offset(left + bodyW * 0.16f, pillY),
        size = Size(pillW, pillH),
        cornerRadius = CornerRadius(pillH / 2f, pillH / 2f),
    )
    drawRoundRect(
        color = Pill,
        topLeft = Offset(left + bodyW * 0.33f, pillY),
        size = Size(pillW, pillH),
        cornerRadius = CornerRadius(pillH / 2f, pillH / 2f),
    )

    drawCircle(ButtonEdge, radius = bodyW * 0.084f, center = Offset(left + bodyW * 0.64f, top + bodyH * 0.78f))
    drawCircle(ButtonRed, radius = bodyW * 0.074f, center = Offset(left + bodyW * 0.64f, top + bodyH * 0.78f))
    drawCircle(ButtonEdge, radius = bodyW * 0.052f, center = Offset(left + bodyW * 0.79f, top + bodyH * 0.71f))
    drawCircle(ButtonGreen, radius = bodyW * 0.044f, center = Offset(left + bodyW * 0.79f, top + bodyH * 0.71f))
}

private fun eyeOpenAmount(state: BmoState, blink: Float): Float {
    if (state == BmoState.Sleeping || state == BmoState.Happy) return 0.08f
    if (state == BmoState.Waking) return 0.28f + 0.72f * blink
    val blinking = blink > 0.93f && state != BmoState.Listening
    return if (blinking) 0.10f else 1f
}
