package com.bmo.companion.character

import android.content.Context
import android.graphics.Path as AndroidPath
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.asComposePath
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Fill
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.core.graphics.PathParser
import org.xmlpull.v1.XmlPullParser
import org.xmlpull.v1.XmlPullParserFactory
import java.io.InputStream
import kotlin.math.cos
import kotlin.math.sin

internal class BmoFaceLibrary(
    private val faces: Map<String, SvgDoc>,
) {
    fun doc(name: String): SvgDoc? = faces[name]

    companion object {
        private val names = listOf(
            "Rosto-01", "Rosto-02", "Rosto-03", "Rosto-04", "Rosto-05", "Rosto-06",
            "Rosto-07", "Rosto-08", "Rosto-09", "Rosto-10", "Rosto-11", "Rosto-12",
            "Rosto-13", "Rosto-14", "Rosto-15", "Rosto-16", "Rosto-17", "Rosto-18",
            "Rosto-19", "Rosto-20", "Rosto-21", "Rosto-22", "Rosto-23", "Rosto-24",
            "Rosto-25",
        )

        fun load(context: Context): BmoFaceLibrary {
            val faces = names.mapNotNull { name ->
                runCatching {
                    context.assets.open("faces/$name.svg").use { stream ->
                        name to parseSvg(stream)
                    }
                }.getOrNull()
            }.toMap()
            return BmoFaceLibrary(faces)
        }
    }
}

internal data class SvgDoc(
    val width: Float,
    val height: Float,
    val nodes: List<SvgNode>,
    val ids: Map<String, SvgNode>,
    val gradients: Map<String, SvgGradient>,
    val masks: Map<String, List<SvgNode>>,
)

internal data class SvgGradient(
    val x1: Float,
    val y1: Float,
    val x2: Float,
    val y2: Float,
    val start: Color,
    val end: Color,
)

internal sealed class SvgNode {
    abstract val id: String?
    abstract val opacity: Float

    data class Group(
        override val id: String?,
        override val opacity: Float,
        val children: List<SvgNode>,
    ) : SvgNode()

    data class Rect(
        override val id: String?,
        override val opacity: Float,
        val x: Float,
        val y: Float,
        val w: Float,
        val h: Float,
        val fill: SvgPaint,
        val stroke: SvgPaint,
        val strokeWidth: Float,
        val transform: SvgTransform?,
        val mask: String? = null,
    ) : SvgNode()

    data class Oval(
        override val id: String?,
        override val opacity: Float,
        val cx: Float,
        val cy: Float,
        val rx: Float,
        val ry: Float,
        val fill: SvgPaint,
        val stroke: SvgPaint,
        val strokeWidth: Float,
        val transform: SvgTransform?,
        val mask: String? = null,
    ) : SvgNode()

    data class Shape(
        override val id: String?,
        override val opacity: Float,
        val path: Path,
        val fill: SvgPaint,
        val stroke: SvgPaint,
        val strokeWidth: Float,
        val cap: StrokeCap,
        val transform: SvgTransform?,
        val mask: String? = null,
    ) : SvgNode()

    data class Use(
        override val id: String?,
        override val opacity: Float,
        val href: String,
        val fill: SvgPaint,
    ) : SvgNode()
}

internal sealed class SvgPaint {
    data object None : SvgPaint()
    data class Solid(val color: Color) : SvgPaint()
    data class Gradient(val id: String) : SvgPaint()
}

internal data class SvgTransform(
    val rotate: Float? = null,
    val cx: Float = 0f,
    val cy: Float = 0f,
    val matrix: FloatArray? = null,
)

internal val MUSIC_FACES = listOf("Rosto-01", "Rosto-04", "Rosto-05", "Rosto-02")
internal const val MUSIC_FACE_HOLD_MS = 2800
internal const val MUSIC_FACE_FADE_MS = 1100
internal const val MUSIC_FACE_STEP_MS = MUSIC_FACE_HOLD_MS + MUSIC_FACE_FADE_MS
internal const val MUSIC_FACE_CYCLE_MS = MUSIC_FACE_STEP_MS * 4

internal data class MusicFaceBlend(
    val from: String,
    val to: String,
    val amount: Float,
)

internal fun musicFaceBlend(progress: Float): MusicFaceBlend {
    val scaled = progress.coerceIn(0f, 0.999f) * MUSIC_FACES.size
    val index = scaled.toInt()
    val local = scaled - index
    val hold = MUSIC_FACE_HOLD_MS.toFloat() / MUSIC_FACE_STEP_MS.toFloat()
    val from = MUSIC_FACES[index]
    val to = MUSIC_FACES[(index + 1) % MUSIC_FACES.size]
    if (local <= hold) {
        return MusicFaceBlend(from, to, 0f)
    }
    val raw = ((local - hold) / (1f - hold)).coerceIn(0f, 1f)
    val eased = raw * raw * (3f - 2f * raw)
    return MusicFaceBlend(from, to, eased)
}

internal fun faceNameFor(snapshot: CharacterSnapshot, musicFace: String = "Rosto-01"): String = when {
    snapshot.face == BmoCue.JokeThink && snapshot.state != BmoState.Speaking -> "Rosto-16"
    snapshot.face == BmoCue.JokeAfter && snapshot.state != BmoState.Speaking -> "Rosto-05"
    snapshot.state == BmoState.Thinking -> "Rosto-16"
    snapshot.state == BmoState.Listening -> "Rosto-15"
    snapshot.state == BmoState.Confused -> "Rosto-06"
    snapshot.state == BmoState.Happy || snapshot.state == BmoState.Sleeping -> "Rosto-04"
    snapshot.state == BmoState.Sad -> "Rosto-11"
    snapshot.state == BmoState.Error -> "Rosto-07"
    snapshot.state == BmoState.Surprised -> "Rosto-13"
    snapshot.state == BmoState.Love -> "Rosto-21"
    snapshot.state == BmoState.Playful -> "Rosto-14"
    snapshot.state == BmoState.Angry -> "Rosto-10"
    snapshot.state == BmoState.Smug -> "Rosto-18"
    snapshot.state == BmoState.Dizzy -> "Rosto-24"
    snapshot.state == BmoState.Speaking -> when (snapshot.mood) {
        BmoState.Happy -> "Rosto-23"
        BmoState.Sad -> "Rosto-12"
        BmoState.Confused -> "Rosto-06"
        BmoState.Error -> "Rosto-07"
        BmoState.Surprised -> "Rosto-13"
        BmoState.Love -> "Rosto-21"
        BmoState.Playful -> "Rosto-14"
        BmoState.Angry -> "Rosto-10"
        BmoState.Smug -> "Rosto-18"
        BmoState.Dizzy -> "Rosto-24"
        else -> "Rosto-01"
    }
    snapshot.musicPlaying && snapshot.state == BmoState.Idle -> musicFace
    else -> "Rosto-01"
}

internal fun talkingMouthName(viseme: Int, mood: BmoState): String = when {
    mood == BmoState.Sad -> "Rosto-12"
    mood == BmoState.Error -> "Rosto-07"
    viseme == 4 -> "Rosto-22"
    viseme == 3 || viseme == 6 -> "Rosto-20"
    else -> "Rosto-02"
}

private data class EyeSpot(
    val cx: Float,
    val cy: Float,
    val rx: Float,
    val ry: Float,
)

internal fun DrawScope.drawSvgFace(
    doc: SvgDoc,
    dest: Rect,
    blink: Float,
    mouthOnly: Boolean = false,
    hideMouth: Boolean = false,
    cornerRadius: Float = 0f,
    alpha: Float = 1f,
) {
    val scaleX = dest.width / doc.width
    val scaleY = dest.height / doc.height
    val fade = alpha.coerceIn(0f, 1f)
    if (fade <= 0f) return
    val blinking = blink > 0.93f
    val clip = Path().apply {
        addRoundRect(RoundRect(dest, CornerRadius(cornerRadius, cornerRadius)))
    }
    clipPath(clip) {
        withTransform({
            translate(dest.left, dest.top)
            scale(scaleX, scaleY, pivot = Offset.Zero)
        }) {
            val eyes = mutableListOf<EyeSpot>()
            drawNodes(
                nodes = doc.nodes,
                doc = doc,
                mouthOnly = mouthOnly,
                hideMouth = hideMouth,
                blinking = blinking && !mouthOnly,
                eyes = eyes,
                inheritedOpacity = fade,
            )
            if (blinking && !mouthOnly) {
                eyes.forEach { eye ->
                    drawOval(
                        color = BmoFace.copy(alpha = fade),
                        topLeft = Offset(eye.cx - eye.rx * 1.18f, eye.cy - eye.ry * 1.18f),
                        size = Size(eye.rx * 2.36f, eye.ry * 2.36f),
                    )
                    val lid = Path().apply {
                        moveTo(eye.cx - eye.rx * 0.92f, eye.cy - eye.ry * 0.08f)
                        quadraticTo(eye.cx, eye.cy + eye.ry * 0.55f, eye.cx + eye.rx * 0.92f, eye.cy - eye.ry * 0.08f)
                    }
                    drawPath(
                        path = lid,
                        color = Color.Black.copy(alpha = fade),
                        style = Stroke(width = (eye.rx * 0.28f).coerceIn(8f, 16f), cap = StrokeCap.Round, join = StrokeJoin.Round),
                    )
                }
            }
        }
    }
}

private fun DrawScope.drawNodes(
    nodes: List<SvgNode>,
    doc: SvgDoc,
    mouthOnly: Boolean,
    hideMouth: Boolean,
    blinking: Boolean,
    eyes: MutableList<EyeSpot>,
    inheritedOpacity: Float = 1f,
) {
    for (node in nodes) {
        val opacity = inheritedOpacity * node.opacity
        when (node) {
            is SvgNode.Group -> drawNodes(
                node.children, doc, mouthOnly, hideMouth, blinking, eyes, opacity,
            )
            is SvgNode.Use -> {
                val target = doc.ids[node.href] as? SvgNode.Shape ?: continue
                val bounds = target.path.getBounds()
                if (!keepNode(bounds.center.x, bounds.center.y, mouthOnly, hideMouth)) continue
                drawShapePaint(target.copy(fill = node.fill, stroke = SvgPaint.None), doc, opacity)
            }
            is SvgNode.Rect -> {
                if (node.w >= doc.width * 0.98f && node.h >= doc.height * 0.98f) continue
                val center = transformPoint(node.x + node.w / 2f, node.y + node.h / 2f, node.transform)
                if (!keepNode(center.x, center.y, mouthOnly, hideMouth)) continue
                withNodeTransform(node.transform) {
                    withMask(doc, node.mask) {
                        drawRectPaint(node, doc, opacity)
                    }
                }
            }
            is SvgNode.Oval -> {
                val center = transformPoint(node.cx, node.cy, node.transform)
                val eye = isEye(node, center)
                if (eye) eyes += EyeSpot(center.x, center.y, node.rx, node.ry)
                if (blinking && eye) continue
                if (!keepNode(center.x, center.y, mouthOnly, hideMouth)) continue
                withNodeTransform(node.transform) {
                    withMask(doc, node.mask) {
                        drawOvalPaint(node, doc, opacity)
                    }
                }
            }
            is SvgNode.Shape -> {
                val bounds = node.path.getBounds()
                val center = transformPoint(bounds.center.x, bounds.center.y, node.transform)
                if (!keepNode(center.x, center.y, mouthOnly, hideMouth)) continue
                withNodeTransform(node.transform) {
                    withMask(doc, node.mask) {
                        drawShapePaint(node, doc, opacity)
                    }
                }
            }
        }
    }
}

private fun keepNode(cx: Float, cy: Float, mouthOnly: Boolean, hideMouth: Boolean): Boolean {
    val mouth = cy >= 360f && cx in 400f..880f
    return when {
        mouthOnly -> mouth
        hideMouth -> !mouth
        else -> true
    }
}

private fun isEye(node: SvgNode.Oval, center: Offset): Boolean {
    val fill = node.fill as? SvgPaint.Solid ?: return false
    return fill.color == Color.Black && center.y < 360f && node.rx < 140f
}

private fun transformPoint(x: Float, y: Float, transform: SvgTransform?): Offset {
    if (transform == null) return Offset(x, y)
    transform.matrix?.let { matrix ->
        return Offset(
            matrix[0] * x + matrix[2] * y + matrix[4],
            matrix[1] * x + matrix[3] * y + matrix[5],
        )
    }
    val angle = transform.rotate ?: return Offset(x, y)
    val radians = Math.toRadians(angle.toDouble())
    val dx = x - transform.cx
    val dy = y - transform.cy
    return Offset(
        (transform.cx + dx * cos(radians) - dy * sin(radians)).toFloat(),
        (transform.cy + dx * sin(radians) + dy * cos(radians)).toFloat(),
    )
}

private inline fun DrawScope.withNodeTransform(transform: SvgTransform?, block: DrawScope.() -> Unit) {
    if (transform == null) {
        block()
        return
    }
    withTransform({
        transform.matrix?.let { matrix ->
            this.transform(
                androidx.compose.ui.graphics.Matrix().apply {
                    values[0] = matrix[0]
                    values[1] = matrix[1]
                    values[4] = matrix[2]
                    values[5] = matrix[3]
                    values[12] = matrix[4]
                    values[13] = matrix[5]
                },
            )
        }
        transform.rotate?.let { angle ->
            rotate(angle, Offset(transform.cx, transform.cy))
        }
    }, block)
}

private inline fun DrawScope.withMask(doc: SvgDoc, mask: String?, block: DrawScope.() -> Unit) {
    val parts = mask?.let { doc.masks[it] }.orEmpty()
    if (parts.isEmpty()) {
        block()
        return
    }
    val clip = Path()
    parts.forEach { part -> appendMask(clip, part, doc) }
    clipPath(clip, block = block)
}

private fun appendMask(clip: Path, node: SvgNode, doc: SvgDoc) {
    when (node) {
        is SvgNode.Group -> node.children.forEach { appendMask(clip, it, doc) }
        is SvgNode.Rect -> clip.addRect(Rect(node.x, node.y, node.x + node.w, node.y + node.h))
        is SvgNode.Oval -> clip.addOval(Rect(node.cx - node.rx, node.cy - node.ry, node.cx + node.rx, node.cy + node.ry))
        is SvgNode.Shape -> clip.addPath(node.path)
        is SvgNode.Use -> (doc.ids[node.href] as? SvgNode.Shape)?.let { clip.addPath(it.path) }
    }
}

private fun DrawScope.drawRectPaint(node: SvgNode.Rect, doc: SvgDoc, opacity: Float) {
    val topLeft = Offset(node.x, node.y)
    val size = androidx.compose.ui.geometry.Size(node.w, node.h)
    paint(node.fill, doc, opacity)?.let { drawRect(brush = it, topLeft = topLeft, size = size) }
    paint(node.stroke, doc, opacity)?.let {
        drawRect(brush = it, topLeft = topLeft, size = size, style = Stroke(width = node.strokeWidth))
    }
}

private fun DrawScope.drawOvalPaint(node: SvgNode.Oval, doc: SvgDoc, opacity: Float) {
    val topLeft = Offset(node.cx - node.rx, node.cy - node.ry)
    val size = androidx.compose.ui.geometry.Size(node.rx * 2f, node.ry * 2f)
    paint(node.fill, doc, opacity)?.let { drawOval(brush = it, topLeft = topLeft, size = size) }
    paint(node.stroke, doc, opacity)?.let {
        drawOval(brush = it, topLeft = topLeft, size = size, style = Stroke(width = node.strokeWidth))
    }
}

private fun DrawScope.drawShapePaint(node: SvgNode.Shape, doc: SvgDoc, opacity: Float) {
    paint(node.fill, doc, opacity)?.let { drawPath(node.path, brush = it, style = Fill) }
    paint(node.stroke, doc, opacity)?.let {
        drawPath(
            node.path,
            brush = it,
            style = Stroke(width = node.strokeWidth, cap = node.cap, join = StrokeJoin.Round),
        )
    }
}

private fun paint(paint: SvgPaint, doc: SvgDoc, opacity: Float): Brush? = when (paint) {
    SvgPaint.None -> null
    is SvgPaint.Solid -> androidx.compose.ui.graphics.SolidColor(paint.color.copy(alpha = paint.color.alpha * opacity))
    is SvgPaint.Gradient -> {
        val gradient = doc.gradients[paint.id] ?: return null
        Brush.linearGradient(
            colors = listOf(gradient.start.copy(alpha = opacity), gradient.end.copy(alpha = opacity)),
            start = Offset(gradient.x1, gradient.y1),
            end = Offset(gradient.x2, gradient.y2),
        )
    }
}

private fun parseSvg(stream: InputStream): SvgDoc {
    val parser = XmlPullParserFactory.newInstance().newPullParser()
    parser.setInput(stream, "UTF-8")
    var width = 1280f
    var height = 720f
    val ids = mutableMapOf<String, SvgNode>()
    val gradients = mutableMapOf<String, SvgGradient>()
    val masks = mutableMapOf<String, List<SvgNode>>()
    val nodes = mutableListOf<SvgNode>()
    var event = parser.eventType
    while (event != XmlPullParser.END_DOCUMENT) {
        if (event == XmlPullParser.START_TAG) {
            when (parser.name) {
                "svg" -> {
                    width = parser.floatAttr("width", 1280f)
                    height = parser.floatAttr("height", 720f)
                    parser.attr("viewBox")?.split(" ")?.takeIf { it.size == 4 }?.let {
                        width = it[2].toFloat()
                        height = it[3].toFloat()
                    }
                }
                "defs" -> parseDefs(parser, ids, gradients, masks)
                else -> parseNode(parser, masks)?.let { node ->
                    nodes += node
                    node.id?.let { ids[it] = node }
                }
            }
        }
        event = parser.next()
    }
    return SvgDoc(width, height, nodes, ids, gradients, masks)
}

private fun parseDefs(
    parser: XmlPullParser,
    ids: MutableMap<String, SvgNode>,
    gradients: MutableMap<String, SvgGradient>,
    masks: MutableMap<String, List<SvgNode>>,
) {
    val depth = parser.depth
    var event = parser.next()
    while (!(event == XmlPullParser.END_TAG && parser.depth == depth && parser.name == "defs")) {
        if (event == XmlPullParser.START_TAG) {
            when (parser.name) {
                "linearGradient" -> parseGradient(parser)?.let { (id, gradient) -> gradients[id] = gradient }
                else -> parseNode(parser, masks)?.let { node -> node.id?.let { ids[it] = node } }
            }
        }
        event = parser.next()
        if (event == XmlPullParser.END_DOCUMENT) break
    }
}

private fun parseGradient(parser: XmlPullParser): Pair<String, SvgGradient>? {
    val id = parser.attr("id") ?: return null
    val x1 = parser.floatAttr("x1")
    val y1 = parser.floatAttr("y1")
    val x2 = parser.floatAttr("x2")
    val y2 = parser.floatAttr("y2")
    val stops = mutableListOf<Color>()
    val depth = parser.depth
    var event = parser.next()
    while (!(event == XmlPullParser.END_TAG && parser.depth == depth && parser.name == "linearGradient")) {
        if (event == XmlPullParser.START_TAG && parser.name == "stop") {
            stops += parseColor(parser.attr("stop-color") ?: "#000000")
        }
        event = parser.next()
        if (event == XmlPullParser.END_DOCUMENT) break
    }
    val start = stops.firstOrNull() ?: Color.Black
    val end = stops.lastOrNull() ?: start
    return id to SvgGradient(x1, y1, x2, y2, start, end)
}

private fun parseNode(parser: XmlPullParser, masks: MutableMap<String, List<SvgNode>>): SvgNode? {
    val id = parser.attr("id")
    val opacity = parser.floatAttr("opacity", 1f)
    val transform = parseTransform(parser.attr("transform"))
    val mask = parseMaskId(parser.attr("mask"))
    return when (parser.name) {
        "g" -> SvgNode.Group(id, opacity, parseChildren(parser, masks))
        "rect" -> SvgNode.Rect(
            id, opacity,
            parser.floatAttr("x"), parser.floatAttr("y"),
            parser.floatAttr("width"), parser.floatAttr("height"),
            parsePaint(parser.attr("fill"), defaultFill = parser.attr("stroke") == null),
            parsePaint(parser.attr("stroke"), defaultFill = false),
            parser.floatAttr("stroke-width", 1f),
            transform,
            mask,
        )
        "ellipse" -> SvgNode.Oval(
            id, opacity,
            parser.floatAttr("cx"), parser.floatAttr("cy"),
            parser.floatAttr("rx"), parser.floatAttr("ry"),
            parsePaint(parser.attr("fill"), defaultFill = parser.attr("stroke") == null),
            parsePaint(parser.attr("stroke"), defaultFill = false),
            parser.floatAttr("stroke-width", 1f),
            transform,
            mask,
        )
        "circle" -> {
            val r = parser.floatAttr("r")
            SvgNode.Oval(
                id, opacity,
                parser.floatAttr("cx"), parser.floatAttr("cy"), r, r,
                parsePaint(parser.attr("fill"), defaultFill = parser.attr("stroke") == null),
                parsePaint(parser.attr("stroke"), defaultFill = false),
                parser.floatAttr("stroke-width", 1f),
                transform,
                mask,
            )
        }
        "path" -> {
            val d = parser.attr("d") ?: return null
            val androidPath = runCatching { PathParser.createPathFromPathData(d) }.getOrNull() ?: AndroidPath()
            SvgNode.Shape(
                id, opacity, androidPath.asComposePath(),
                parsePaint(parser.attr("fill"), defaultFill = parser.attr("stroke") == null),
                parsePaint(parser.attr("stroke"), defaultFill = false),
                parser.floatAttr("stroke-width", 1f),
                if (parser.attr("stroke-linecap") == "round") StrokeCap.Round else StrokeCap.Butt,
                transform,
                mask,
            )
        }
        "mask" -> {
            val maskId = parser.attr("id")
            val children = parseChildren(parser, masks)
            if (maskId != null) masks[maskId] = children
            null
        }
        "use" -> SvgNode.Use(
            id, opacity,
            (
                parser.attr("href")
                    ?: parser.attr("xlink:href")
                    ?: parser.getAttributeValue("http://www.w3.org/1999/xlink", "href")
                    ?: ""
                ).removePrefix("#"),
            parsePaint(parser.attr("fill"), defaultFill = true),
        )
        "clipPath", "filter", "linearGradient" -> {
            skip(parser)
            null
        }
        else -> {
            skip(parser)
            null
        }
    }
}

private fun parseChildren(parser: XmlPullParser, masks: MutableMap<String, List<SvgNode>>): List<SvgNode> {
    val children = mutableListOf<SvgNode>()
    val depth = parser.depth
    var event = parser.next()
    while (!(event == XmlPullParser.END_TAG && parser.depth == depth)) {
        if (event == XmlPullParser.START_TAG) {
            parseNode(parser, masks)?.let { children += it }
        }
        event = parser.next()
        if (event == XmlPullParser.END_DOCUMENT) break
    }
    return children
}

private fun skip(parser: XmlPullParser) {
    if (parser.isEmptyElementTag) return
    val depth = parser.depth
    var event = parser.next()
    while (!(event == XmlPullParser.END_TAG && parser.depth == depth)) {
        event = parser.next()
        if (event == XmlPullParser.END_DOCUMENT) break
    }
}

private fun parsePaint(raw: String?, defaultFill: Boolean): SvgPaint {
    val value = raw?.trim().orEmpty()
    return when {
        value.isEmpty() -> if (defaultFill) SvgPaint.Solid(Color.Black) else SvgPaint.None
        value == "none" -> SvgPaint.None
        value.startsWith("url(#") -> SvgPaint.Gradient(value.removePrefix("url(#").removeSuffix(")"))
        else -> SvgPaint.Solid(parseColor(value))
    }
}

private fun parseColor(raw: String): Color {
    val value = raw.trim()
    return when (value) {
        "black" -> Color.Black
        "white" -> Color.White
        "none" -> Color.Transparent
        else -> {
            val hex = value.removePrefix("#")
            val parsed = hex.toLong(16)
            if (hex.length == 6) Color(0xFF000000 or parsed) else Color(parsed)
        }
    }
}

private fun parseMaskId(raw: String?): String? {
    val value = raw?.trim().orEmpty()
    if (!value.startsWith("url(#")) return null
    return value.removePrefix("url(#").removeSuffix(")")
}

private fun parseTransform(raw: String?): SvgTransform? {
    val value = raw?.trim().orEmpty()
    if (value.isEmpty()) return null
    Regex("""rotate\(\s*([-\d.]+)(?:[,\s]+([-\d.]+)[,\s]+([-\d.]+))?\s*\)""").find(value)?.let {
        return SvgTransform(
            rotate = it.groupValues[1].toFloat(),
            cx = it.groupValues.getOrNull(2)?.toFloatOrNull() ?: 0f,
            cy = it.groupValues.getOrNull(3)?.toFloatOrNull() ?: 0f,
        )
    }
    Regex("""matrix\(\s*([^)]+)\)""").find(value)?.let {
        val parts = it.groupValues[1].split(Regex("[,\\s]+")).mapNotNull { part -> part.toFloatOrNull() }
        if (parts.size == 6) return SvgTransform(matrix = parts.toFloatArray())
    }
    return null
}

private fun XmlPullParser.attr(name: String): String? = getAttributeValue(null, name)

private fun XmlPullParser.floatAttr(name: String, fallback: Float = 0f): Float =
    attr(name)?.toFloatOrNull() ?: fallback
