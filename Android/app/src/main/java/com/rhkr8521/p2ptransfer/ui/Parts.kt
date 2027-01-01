package com.rhkr8521.p2ptransfer.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.MutableTransitionState
import androidx.compose.animation.fadeIn
import androidx.compose.animation.slideInVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.paneTitle
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.text.input.VisualTransformation

private val round = RoundedCornerShape(14.dp)

@Composable
fun Words(
    text: String, modifier: Modifier = Modifier, size: TextUnit = 16.sp, bold: Boolean = false, color: Color = LocalPalette.current.ink, lines: Int = Int.MAX_VALUE, align: TextAlign? = null,
) = Text(text, modifier, color = color, fontSize = size, fontWeight = if (bold) FontWeight.Bold else FontWeight.Normal, lineHeight = size * 1.35f, maxLines = lines, overflow = TextOverflow.Ellipsis, textAlign = align)

@Composable
fun Title(text: String, trailing: @Composable () -> Unit = {}) = Row(
    Modifier.fillMaxWidth().heightIn(min = 48.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically,
) {
    Words(text, Modifier.weight(1f).semantics { heading() }, 28.sp, true, lines = 1)
    trailing()
}

@Composable
fun Card(modifier: Modifier = Modifier, padding: PaddingValues = PaddingValues(16.dp), gap: Int = 0, content: @Composable ColumnScope.() -> Unit) {
    val palette = LocalPalette.current
    Column(modifier.fillMaxWidth().clip(round).background(palette.card).border(1.dp, palette.line, round).padding(padding), Arrangement.spacedBy(gap.dp), content = content)
}

/** 아이콘, 두 줄 글, 오른쪽 내용으로 된 카드 한 줄 */
@Composable
fun RowScope.Labels(title: String, detail: String?) = Column(Modifier.weight(1f), Arrangement.spacedBy(1.dp)) {
    Words(title, bold = true, lines = 1)
    if (!detail.isNullOrEmpty()) Words(detail, size = 14.sp, color = LocalPalette.current.sub, lines = 1)
}

@Composable
fun Badge(icon: ImageVector, orange: Boolean = false, size: Int = 44) {
    val palette = LocalPalette.current
    Box(Modifier.size(size.dp).clip(RoundedCornerShape(12.dp)).background(if (orange) palette.orangeSoft else palette.blueSoft), Alignment.Center) {
        Icon(icon, null, Modifier.size((size / 2).dp), if (orange) palette.orange else palette.blue)
    }
}

enum class Look { Main, Plain, Danger }

@Composable
fun Action(text: String, modifier: Modifier = Modifier, look: Look = Look.Main, enabled: Boolean = true, tall: Boolean = false, onClick: () -> Unit) {
    val palette = LocalPalette.current
    val colors = when (look) {
        Look.Main -> ButtonDefaults.buttonColors(palette.blue, palette.onBlue, palette.line, palette.sub)
        Look.Plain -> ButtonDefaults.buttonColors(palette.card, palette.ink, palette.card, palette.sub)
        Look.Danger -> ButtonDefaults.buttonColors(palette.badSoft, palette.bad, palette.line, palette.sub)
    }
    Button(
        onClick, modifier.heightIn(min = if (tall) 54.dp else 48.dp), enabled, RoundedCornerShape(12.dp), colors,
        border = if (look == Look.Plain) BorderStroke(1.dp, palette.line) else null, contentPadding = PaddingValues(horizontal = 22.dp, vertical = 8.dp),
    ) { Text(text, fontSize = 16.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis) }
}

/** 글자만 있는 버튼 */
@Composable
fun Link(text: String, color: Color = LocalPalette.current.blue, onClick: () -> Unit) = Box(
    Modifier.clip(RoundedCornerShape(10.dp)).clickable(role = Role.Button, onClick = onClick).heightIn(min = 44.dp).padding(horizontal = 8.dp), Alignment.Center,
) { Words(text, size = 15.sp, bold = true, color = color, lines = 1) }

@Composable
fun IconAction(icon: ImageVector, label: String, color: Color = LocalPalette.current.sub, onClick: () -> Unit) = Box(
    Modifier.size(44.dp).clip(RoundedCornerShape(12.dp)).clickable(role = Role.Button, onClick = onClick).semantics { contentDescription = label }, Alignment.Center,
) { Icon(icon, null, Modifier.size(21.dp), color) }

@Composable
fun Segments(labels: List<String>, selected: Int, onSelect: (Int) -> Unit) {
    val palette = LocalPalette.current
    val inner = RoundedCornerShape(10.dp)
    Row(Modifier.fillMaxWidth().clip(round).background(if (palette.dark) palette.background else Color(0xFFEDF2F8)).border(1.dp, palette.line, round).padding(5.dp).selectableGroup()) {
        labels.forEachIndexed { at, label ->
            val on = at == selected
            Box(
                Modifier.weight(1f).then(if (on) Modifier.shadow(if (palette.dark) 0.dp else 1.dp, inner).background(palette.card, inner) else Modifier).clip(inner)
                    .selectable(on, role = Role.Tab) { onSelect(at) }.heightIn(min = 40.dp).padding(horizontal = 6.dp),
                Alignment.Center,
            ) { Words(label, size = 15.sp, bold = true, color = if (on) palette.blue else palette.sub, lines = 1) }
        }
    }
}

/** 목록이 비었을 때. 가로세로 가운데에 온다. */
@Composable
fun Empty(text: String, modifier: Modifier = Modifier) = Box(modifier.fillMaxWidth().padding(24.dp), Alignment.Center) {
    Words(text, size = 15.sp, color = LocalPalette.current.sub, align = TextAlign.Center)
}

@Composable
fun Field(label: String, value: String, hint: String = "", keyboard: KeyboardOptions = KeyboardOptions.Default, secret: VisualTransformation = VisualTransformation.None, onChange: (String) -> Unit) {
    val palette = LocalPalette.current
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Words(label, size = 14.sp, color = palette.sub)
        BasicTextField(value, onChange, Modifier.fillMaxWidth().semantics { contentDescription = label }, textStyle = TextStyle(palette.ink, 16.sp), singleLine = true, cursorBrush = SolidColor(palette.blue), keyboardOptions = keyboard, visualTransformation = secret) { field ->
            Box(Modifier.heightIn(min = 50.dp).clip(RoundedCornerShape(12.dp)).background(palette.background).border(1.dp, palette.line, RoundedCornerShape(12.dp)).padding(horizontal = 14.dp), Alignment.CenterStart) {
                if (value.isEmpty()) Words(hint, color = palette.sub, lines = 1)
                field()
            }
        }
    }
}

/** 아래에서 올라오는 창 */
@Composable
fun Sheet(title: String, edge: Color = Color.Transparent, onClose: (() -> Unit)?, content: @Composable ColumnScope.() -> Unit) {
    val palette = LocalPalette.current
    val top = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp)
    val shown = remember { MutableTransitionState(false).apply { targetState = true } }
    Box(
        Modifier.fillMaxSize().background(Color.Black.copy(alpha = 0.55f)).clickable(remember { MutableInteractionSource() }, null, enabled = onClose != null) { onClose?.invoke() }.semantics { paneTitle = title },
        Alignment.BottomCenter,
    ) {
        AnimatedVisibility(shown, enter = slideInVertically { it / 3 } + fadeIn()) {
            Box(Modifier.widthIn(max = 560.dp).clip(top).background(edge).clickable(remember { MutableInteractionSource() }, null) {}) {
                Column(
                    Modifier.padding(top = if (edge == Color.Transparent) 0.dp else 4.dp).fillMaxWidth().clip(top).background(palette.card).verticalScroll(rememberScrollState())
                        .windowInsetsPadding(WindowInsets.navigationBars.union(WindowInsets.ime)).padding(22.dp),
                    Arrangement.spacedBy(16.dp), content = content,
                )
            }
        }
    }
}
