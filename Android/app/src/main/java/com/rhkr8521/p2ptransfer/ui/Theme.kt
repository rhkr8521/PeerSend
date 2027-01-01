package com.rhkr8521.p2ptransfer.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.dp
import com.rhkr8521.p2ptransfer.Texts

// 색과 아이콘은 PC, iPhone과 같다 (web/src/styles.css, web/src/icons.jsx)

class Palette(
    val dark: Boolean, val background: Color, val card: Color, val ink: Color, val sub: Color, val line: Color, val blue: Color, val blueSoft: Color,
    val orange: Color, val orangeSoft: Color, val good: Color, val goodSoft: Color, val bad: Color, val badSoft: Color, val onBlue: Color,
)

private val light = Palette(
    false, Color(0xFFF4F7FB), Color(0xFFFFFFFF), Color(0xFF10243B), Color(0xFF5A6D83), Color(0xFFD7E0EA), Color(0xFF17508F), Color(0xFFE6EFF9),
    Color(0xFFE8730C), Color(0xFFFDEEE0), Color(0xFF16794A), Color(0xFFE2F4EA), Color(0xFFB3261E), Color(0xFFFBE9E7), Color.White,
)
private val dark = Palette(
    true, Color(0xFF0D1724), Color(0xFF152232), Color(0xFFEDF3FA), Color(0xFF9DB0C5), Color(0xFF2A3B50), Color(0xFF5D9FE6), Color(0xFF1B314B),
    Color(0xFFFF9A47), Color(0xFF3B2A1B), Color(0xFF5FCF97), Color(0xFF17372A), Color(0xFFFF9C92), Color(0xFF42211F), Color(0xFF08203A),
)

val LocalPalette = staticCompositionLocalOf { light }
val LocalTexts = staticCompositionLocalOf { Texts.current() }

@Composable
fun Theme(content: @Composable () -> Unit) {
    val palette = if (isSystemInDarkTheme()) dark else light
    val scheme = (if (palette.dark) darkColorScheme() else lightColorScheme()).copy(
        primary = palette.blue, onPrimary = palette.onBlue, background = palette.background, onBackground = palette.ink, surface = palette.card, onSurface = palette.ink,
        onSurfaceVariant = palette.sub, outline = palette.line, error = palette.bad,
    )
    CompositionLocalProvider(LocalPalette provides palette, LocalTexts provides Texts.current()) { MaterialTheme(scheme, content = content) }
}

private fun icon(vararg paths: String): ImageVector = ImageVector.Builder(defaultWidth = 24.dp, defaultHeight = 24.dp, viewportWidth = 24f, viewportHeight = 24f).apply {
    for (path in paths) addPath(addPathNodes(path), stroke = SolidColor(Color.Black), strokeLineWidth = 1.8f, strokeLineCap = StrokeCap.Round, strokeLineJoin = StrokeJoin.Round)
}.build()

private fun box(x: Float, y: Float, w: Float, h: Float, r: Float) =
    "M${x + r} ${y}h${w - 2 * r}a$r $r 0 0 1 $r ${r}v${h - 2 * r}a$r $r 0 0 1 ${-r} ${r}h${-(w - 2 * r)}a$r $r 0 0 1 ${-r} ${-r}v${-(h - 2 * r)}a$r $r 0 0 1 $r ${-r}z"

private fun circle(x: Float, y: Float, r: Float) = "M${x - r} ${y}a$r $r 0 1 0 ${2 * r} 0a$r $r 0 1 0 ${-2 * r} 0z"

object Icons {
    val pc = icon(box(3f, 4f, 18f, 12f, 2f), "M8 20h8M12 16v4")
    val phone = icon(box(7f, 2.5f, 10f, 19f, 2.5f), "M11 18.5h2")
    val file = icon("M6 3h8l4 4v14H6z", "M14 3v4h4")
    val image = icon(box(3f, 4f, 18f, 16f, 2f), "M3 16l5-5 4 4 3-3 6 6", circle(15.5f, 8.5f, 1.2f))
    val video = icon(box(3f, 5f, 13f, 14f, 2f), "M16 10.5l5-3v9l-5-3")
    val send = icon("M4 12l16-8-6 16-3-6z")
    val settings = icon("M4 7h10M18 7h2M4 17h2M10 17h10", circle(16f, 7f, 2f), circle(8f, 17f, 2f))
    val close = icon("M6 6l12 12M18 6L6 18")
    val check = icon("M5 12.5l4.5 4.5L19 7.5")
    val refresh = icon("M20 11a8 8 0 1 0-2 6M20 5v6h-6")
    val alert = icon(circle(12f, 12f, 9f), "M12 7.5v5.5M12 16.5v.01")
    val download = icon("M12 4v11M7.5 11l4.5 4.5L16.5 11M5 20h14")

    fun device(os: String) = if (os in listOf("android", "ios", "ipados")) phone else pc
}
