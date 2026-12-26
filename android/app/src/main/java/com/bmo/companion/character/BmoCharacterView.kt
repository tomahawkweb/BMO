package com.bmo.companion.character

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Fill
import androidx.compose.ui.graphics.drawscope.Stroke

internal val BmoBody = Color(0xFF2BB8A8)
internal val BmoFace = Color(0xFFD4EDC4)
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
    val talk by motion.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(180, easing = LinearEasing), RepeatMode.Reverse),
        label = "talk",
    )

    Canvas(modifier = modifier.fillMaxSize()) {
        drawBmo(snapshot, breath, blink, talk)
    }
}

private fun DrawScope.drawBmo(
    snapshot: CharacterSnapshot,
    breath: Float,
    blink: Float,
    talk: Float,
) {
    drawRect(BmoBody)

    val layout = bmoLayout(size.width, size.height)
    val bodyH = layout.bodyH
    val bodyW = layout.bodyW
    val left = layout.left
    val top = layout.top
    val bob = when {
        snapshot.state == BmoState.Sleeping -> bodyH * 0.006f
        snapshot.state == BmoState.Happy || snapshot.face == BmoCue.JokeAfter -> -bodyH * 0.008f * breath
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

    drawFace(snapshot, faceLeft, faceTop, faceW, faceH, blink, talk)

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
        BmoState.Listening, BmoState.Speaking, BmoState.Error -> 0.45f + 0.55f * breath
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
    blink: Float,
    talk: Float,
) {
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
    val eyeOpen = eyeOpenAmount(snapshot.state, blink)
    val closedHappy = snapshot.state == BmoState.Happy || snapshot.state == BmoState.Sleeping

    if (closedHappy && snapshot.state != BmoState.Waking) {
        drawClosedEye(cx - eyeGap, eyeY, faceW)
        drawClosedEye(cx + eyeGap, eyeY, faceW)
    } else {
        drawOpenEye(cx - eyeGap, eyeY, faceW, eyeOpen, snapshot.state)
        drawOpenEye(cx + eyeGap, eyeY, faceW, eyeOpen, snapshot.state)
    }

    if (snapshot.state == BmoState.Confused) {
        drawBrow(cx - eyeGap, eyeY - faceH * 0.16f, faceW, tilt = -1f)
        drawBrow(cx + eyeGap, eyeY - faceH * 0.16f, faceW, tilt = 1f)
    }
    if (snapshot.state == BmoState.Sad || snapshot.state == BmoState.Error) {
        drawBrow(cx - eyeGap, eyeY - faceH * 0.15f, faceW, tilt = 1f)
        drawBrow(cx + eyeGap, eyeY - faceH * 0.15f, faceW, tilt = -1f)
    }

    drawMouth(cx, mouthY, faceW, faceH, snapshot, talk)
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

private fun DrawScope.drawMouth(
    x: Float,
    y: Float,
    faceW: Float,
    faceH: Float,
    snapshot: CharacterSnapshot,
    talk: Float,
) {
    val stroke = faceW * 0.018f
    when {
        snapshot.state == BmoState.Speaking -> {
            val open = (0.35f + snapshot.speechEnergy * 0.55f + talk * 0.18f).coerceIn(0.28f, 1f)
            val wide = when (snapshot.viseme) {
                1 -> 0.10f
                3 -> 0.20f
                4 -> 0.12f
                6 -> 0.19f
                else -> 0.16f
            }
            drawOpenMouth(x, y, faceW * wide, faceH * 0.22f * open)
        }
        snapshot.state == BmoState.Happy -> {
            drawOpenMouth(x, y, faceW * 0.18f, faceH * 0.20f)
        }
        snapshot.state == BmoState.Sad || snapshot.state == BmoState.Error -> {
            drawCurveMouth(x, y + faceH * 0.02f, faceW * 0.16f, stroke, smile = false)
        }
        snapshot.state == BmoState.Sleeping -> {
            drawCurveMouth(x, y, faceW * 0.12f, stroke, smile = true)
        }
        snapshot.state == BmoState.Confused -> {
            drawLine(
                color = Ink,
                start = Offset(x - faceW * 0.06f, y),
                end = Offset(x + faceW * 0.06f, y + faceW * 0.01f),
                strokeWidth = stroke,
                cap = StrokeCap.Round,
            )
        }
        else -> {
            drawCurveMouth(x, y, faceW * 0.18f, stroke, smile = true)
        }
    }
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

private fun DrawScope.drawOpenMouth(x: Float, y: Float, width: Float, height: Float) {
    val path = Path().apply {
        moveTo(x - width / 2f, y - height * 0.15f)
        quadraticTo(x - width / 2f, y + height * 0.85f, x, y + height)
        quadraticTo(x + width / 2f, y + height * 0.85f, x + width / 2f, y - height * 0.15f)
        quadraticTo(x, y - height * 0.42f, x - width / 2f, y - height * 0.15f)
        close()
    }
    drawPath(path, MouthFill, style = Fill)
    drawPath(path, Ink, style = Stroke(width = width * 0.08f, cap = StrokeCap.Round, join = StrokeJoin.Round))
    drawRoundRect(
        color = Teeth,
        topLeft = Offset(x - width * 0.38f, y - height * 0.18f),
        size = Size(width * 0.76f, height * 0.22f),
        cornerRadius = CornerRadius(height * 0.06f, height * 0.06f),
    )
    drawOval(
        color = Tongue,
        topLeft = Offset(x - width * 0.28f, y + height * 0.42f),
        size = Size(width * 0.56f, height * 0.38f),
    )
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
