package com.rhkr8521.p2ptransfer.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.rhkr8521.p2ptransfer.Actions
import com.rhkr8521.p2ptransfer.State
import com.rhkr8521.p2ptransfer.Texts
import com.rhkr8521.p2ptransfer.core.Finished
import com.rhkr8521.p2ptransfer.core.Outgoing
import com.rhkr8521.p2ptransfer.core.Phase
import com.rhkr8521.p2ptransfer.core.Request
import com.rhkr8521.p2ptransfer.core.Transfer
import kotlinx.coroutines.delay

@Composable
fun PeerSend(state: State, actions: Actions, first: Int = 0, firstFar: Boolean = false) = Theme {
    val palette = LocalPalette.current
    var tab by rememberSaveable { mutableIntStateOf(first) }
    var far by rememberSaveable { mutableStateOf(firstFar) }
    var sheet by remember { mutableStateOf<(@Composable () -> Unit)?>(null) }
    LaunchedEffect(state.request != null) { if (state.request != null) sheet = null }
    LaunchedEffect(state.transfer != null) { if (state.transfer != null) tab = 0 }
    BackHandler(tab != 0) { tab = 0 }
    val covered = sheet != null || state.request != null
    Box(Modifier.fillMaxSize().background(palette.background)) {
        Column(Modifier.fillMaxSize().then(if (covered) Modifier.clearAndSetSemantics { } else Modifier)) {
            Box(Modifier.weight(1f).fillMaxWidth().windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Horizontal)).statusBarsPadding(), Alignment.TopCenter) {
                Box(Modifier.widthIn(max = 560.dp).fillMaxSize()) {
                    when (tab) {
                        0 -> SendScreen(state, actions, far, { far = it }) { sheet = it }
                        1 -> ReceivedScreen(state, actions) { sheet = it }
                        else -> SettingsScreen(state, actions) { sheet = it }
                    }
                }
            }
            state.notice?.let { Notice(it, actions) { tab = 1 } }
            Tabs(tab, state.update) { tab = it }
        }
        sheet?.let {
            BackHandler { sheet = null }
            it()
        }
        state.request?.let { request ->
            BackHandler { } // 받을지 말지 골라야 한다
            Incoming(request, actions)
        }
    }
}

@Composable
private fun Tabs(selected: Int, mark: Boolean, onSelect: (Int) -> Unit) {
    val palette = LocalPalette.current
    val t = LocalTexts.current
    Column(Modifier.fillMaxWidth().background(palette.card), horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.fillMaxWidth().height(1.dp).background(palette.line))
        Row(Modifier.navigationBarsPadding().widthIn(max = 560.dp).fillMaxWidth().selectableGroup()) {
            listOf(Icons.send to t.send, Icons.download to t.received, Icons.settings to t.settings).forEachIndexed { at, (icon, label) ->
                val color = if (at == selected) palette.blue else palette.sub
                Column(
                    Modifier.weight(1f).selectable(at == selected, role = Role.Tab) { onSelect(at) }.padding(top = 10.dp, bottom = 8.dp),
                    Arrangement.spacedBy(3.dp), Alignment.CenterHorizontally,
                ) {
                    Box {
                        Icon(icon, null, Modifier.size(24.dp), color)
                        if (at == 2 && mark) Box(Modifier.align(Alignment.TopEnd).size(8.dp).clip(CircleShape).background(palette.orange))
                    }
                    Words(label, size = 13.sp, bold = true, color = color, lines = 1)
                }
            }
        }
    }
}

/** 끝난 일을 알린다. 잘된 일은 잠시 뒤 스스로 사라진다. */
@Composable
private fun ColumnScope.Notice(result: Finished, actions: Actions, onSee: () -> Unit) {
    val palette = LocalPalette.current
    val t = LocalTexts.current
    val good = result.error.isEmpty()
    if (good) LaunchedEffect(result) {
        delay(8000)
        actions.closeNotice()
    }
    Card(Modifier.align(Alignment.CenterHorizontally).padding(start = 20.dp, end = 20.dp, bottom = 12.dp).widthIn(max = 520.dp).semantics { liveRegion = LiveRegionMode.Polite }, PaddingValues(start = 16.dp, top = 8.dp, bottom = 8.dp, end = 6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(if (good) Icons.check else Icons.alert, null, Modifier.size(22.dp), if (good) palette.good else palette.bad)
            Column(Modifier.weight(1f).padding(vertical = 6.dp)) {
                Words(if (!good) t.error(result.error) else if (result.sending) t.sent(result.peer, result.count) else t.receivedFrom(result.peer, result.count), size = 15.sp, bold = true)
                if (!good && !result.sending && result.count > 0) Words(t.partly(result.count), size = 14.sp, color = palette.sub)
            }
            if (!result.sending && result.count > 0) Link(t.see) {
                onSee()
                actions.closeNotice()
            }
            IconAction(Icons.close, t.close, onClick = actions::closeNotice)
        }
    }
}

// ===== 보내기 =====

@Composable
private fun SendScreen(state: State, actions: Actions, far: Boolean, setFar: (Boolean) -> Unit, show: ((@Composable () -> Unit)?) -> Unit) {
    val palette = LocalPalette.current
    val t = LocalTexts.current
    var picked by rememberSaveable { mutableStateOf<String?>(null) }
    val peer = state.peers.find { it.id == picked }
    val head: @Composable () -> Unit = { Title(t.send) { Words(state.name, Modifier.widthIn(max = 180.dp), 15.sp, color = palette.sub, lines = 1) } }
    if (state.transfer != null) {
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp, 14.dp), Arrangement.spacedBy(14.dp)) {
            head()
            Moving(state.transfer, actions)
        }
        return
    }
    Column(Modifier.fillMaxSize().padding(20.dp, 14.dp), Arrangement.spacedBy(14.dp)) {
        head()
        Segments(listOf(t.nearby, t.far), if (far) 1 else 0) { setFar(it == 1) }
        if (far) {
            Column(Modifier.weight(1f).verticalScroll(rememberScrollState()), Arrangement.spacedBy(14.dp)) { Far(state, actions) { FilesSheet(actions, state.files, show) } }
        } else if (state.peers.isEmpty()) {
            Card(Modifier.weight(1f), PaddingValues(0.dp)) {
                Column(Modifier.fillMaxSize(), Arrangement.Center, Alignment.CenterHorizontally) {
                    Words(t.noPeers, size = 15.sp, color = palette.sub, align = TextAlign.Center)
                    Link(t.refresh, onClick = actions::search)
                }
            }
        } else {
            LazyColumn(Modifier.weight(1f).selectableGroup(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                items(state.peers, { it.id }) { item ->
                    val on = item.id == picked
                    val shape = RoundedCornerShape(14.dp)
                    Row(
                        Modifier.fillMaxWidth().clip(shape).background(if (on) palette.blueSoft else palette.card).border(if (on) 2.dp else 1.dp, if (on) palette.blue else palette.line, shape)
                            .selectable(on, role = Role.RadioButton) { picked = item.id }.padding(14.dp),
                        Arrangement.spacedBy(13.dp), Alignment.CenterVertically,
                    ) {
                        Badge(Icons.device(item.os), Icons.device(item.os) == Icons.phone)
                        Labels(item.name, Texts.systems[item.os])
                        if (on) Icon(Icons.check, null, Modifier.size(22.dp), palette.ink)
                    }
                }
            }
        }
        Picked(state, actions, show)
        if (!far) {
            val ready = peer != null && state.files.isNotEmpty() && !state.adding
            Action(if (peer == null && state.files.isNotEmpty()) t.pickPeer else peer?.let { t.sendTo(it.name) } ?: t.send, Modifier.fillMaxWidth(), enabled = ready, tall = true) { peer?.let(actions::send) }
        }
    }
}

@Composable
private fun Picked(state: State, actions: Actions, show: ((@Composable () -> Unit)?) -> Unit) {
    val t = LocalTexts.current
    Card(padding = PaddingValues(14.dp)) {
        if (state.files.isEmpty()) {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                for (photos in listOf(true, false)) Pick(photos, state.adding, Modifier.weight(1f), actions)
            }
        } else {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(13.dp)) {
                val only = state.files.singleOrNull()
                val media = state.files.all { it.media }
                Badge(if (media) Icons.image else Icons.file)
                Labels(if (state.adding) t.adding else only?.name ?: if (media) t.photos(state.files.size) else t.count(state.files.size), t.size(state.files.sumOf { it.size }))
                Link(t.change) { FilesSheet(actions, state.files, show) }
            }
        }
    }
}

@Composable
private fun Pick(photos: Boolean, busy: Boolean, modifier: Modifier, actions: Actions, done: () -> Unit = {}) {
    val palette = LocalPalette.current
    val t = LocalTexts.current
    val shape = RoundedCornerShape(12.dp)
    Row(
        modifier.clip(shape).background(palette.blueSoft).clickable(!busy, role = Role.Button) {
            done()
            actions.pick(photos)
        }.heightIn(min = 54.dp).padding(horizontal = 10.dp),
        Arrangement.spacedBy(9.dp, Alignment.CenterHorizontally), Alignment.CenterVertically,
    ) {
        Icon(if (photos) Icons.image else Icons.file, null, Modifier.size(22.dp), palette.blue)
        Words(if (busy) t.adding else if (photos) t.photosAndVideos else t.otherFiles, size = 15.sp, bold = true, color = palette.blue, lines = 1)
    }
}

private fun FilesSheet(actions: Actions, files: List<Outgoing>, show: ((@Composable () -> Unit)?) -> Unit) = show {
    val t = LocalTexts.current
    var left by remember { mutableStateOf(files) }
    Sheet(t.files, onClose = { show(null) }) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Words(t.files, Modifier.weight(1f), 20.sp, true)
            if (left.isNotEmpty()) Link(t.clear, LocalPalette.current.bad) {
                actions.clearFiles()
                left = emptyList()
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) { for (photos in listOf(true, false)) Pick(photos, false, Modifier.weight(1f), actions) { show(null) } }
        if (left.isNotEmpty()) LazyColumn(Modifier.heightIn(max = 320.dp)) {
            items(left, { it.id }) { file ->
                Row(Modifier.heightIn(min = 56.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
                    Labels(file.name, t.size(file.size))
                    IconAction(Icons.close, t.remove(file.name)) {
                        actions.removeFile(file.id)
                        left = left - file
                    }
                }
            }
        }
        Action(t.done, Modifier.align(Alignment.End)) { show(null) }
    }
}

@Composable
private fun Far(state: State, actions: Actions, addFiles: () -> Unit) {
    val palette = LocalPalette.current
    val t = LocalTexts.current
    if (!state.remote) {
        Card {
            Column(Modifier.fillMaxWidth().padding(vertical = 12.dp), Arrangement.spacedBy(14.dp), Alignment.CenterHorizontally) {
                Words(t.off, size = 15.sp, color = palette.sub, align = TextAlign.Center)
                Action(t.turnOn) { actions.setRemote(true) }
            }
        }
        return
    }
    Card(padding = PaddingValues(16.dp, 20.dp)) {
        Column(Modifier.fillMaxWidth().heightIn(min = 84.dp), Arrangement.Center, Alignment.CenterHorizontally) {
            val code = state.tunnel.code
            if (code == null) {
                Words(t.remoteError(state.tunnel.error), size = 15.sp, color = if (state.tunnel.error in listOf("", "connect")) palette.sub else palette.bad, align = TextAlign.Center)
            } else {
                Words(t.myCode, size = 14.sp, color = palette.sub)
                Words("${code.take(3)} ${code.drop(3)}", Modifier.semantics { contentDescription = code.toList().joinToString(" ") }, 44.sp, true, lines = 1)
            }
        }
    }
    var code by rememberSaveable { mutableStateOf("") }
    var focused by remember { mutableStateOf(false) }
    val focus = LocalFocusManager.current
    Card(padding = PaddingValues(20.dp), gap = 14) {
        Words(t.peerCode, bold = true)
        BasicTextField(
            code, { code = it.filter(Char::isDigit).take(6) }, Modifier.fillMaxWidth().onFocusChanged { focused = it.isFocused }.semantics { contentDescription = t.peerCode },
            textStyle = TextStyle(palette.ink), keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword), singleLine = true,
        ) {
            Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp)) {
                repeat(6) { at ->
                    val on = focused && at == minOf(code.length, 5)
                    val shape = RoundedCornerShape(10.dp)
                    Box(Modifier.weight(1f).height(52.dp).clip(shape).background(palette.card).border(if (on) 2.dp else 1.dp, if (on) palette.blue else palette.line, shape), Alignment.Center) {
                        Words(code.getOrNull(at)?.toString().orEmpty(), size = 24.sp, bold = true)
                    }
                }
            }
        }
        Action(t.connect, Modifier.align(Alignment.End), enabled = code.length == 6 && !state.adding) {
            focus.clearFocus()
            if (state.files.isEmpty()) addFiles() else actions.send(code)
        }
    }
}

@Composable
private fun Moving(transfer: Transfer, actions: Actions) {
    val palette = LocalPalette.current
    val t = LocalTexts.current
    val part = if (transfer.total > 0) (transfer.done.toFloat() / transfer.total).coerceIn(0f, 1f) else 0f
    Card(padding = PaddingValues(20.dp), gap = 18) {
        Words(if (transfer.sending) t.sendingTo(transfer.peer) else t.receivingFrom(transfer.peer), size = 17.sp, bold = true, lines = 2)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            val theirs = Icons.device(transfer.os)
            Badge(if (transfer.sending) Icons.phone else theirs)
            Box(Modifier.weight(1f).height(9.dp).clip(CircleShape).background(palette.line).semantics { progressBarRangeInfo = ProgressBarRangeInfo(part, 0f..1f) }) {
                Box(Modifier.fillMaxHeight().fillMaxWidth(part).clip(CircleShape).background(Brush.horizontalGradient(listOf(palette.blue, palette.orange))))
            }
            Badge(if (transfer.sending) theirs else Icons.phone, true)
        }
        if (transfer.phase == Phase.Moving) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Words("${(part * 100).toInt()}%", Modifier.weight(1f), 40.sp, true, lines = 1)
                Column(horizontalAlignment = Alignment.End) {
                    transfer.remaining?.let { Words(t.left(t.duration(it)), bold = true) }
                    if (transfer.speed > 0) Words(t.perSecond(t.size(transfer.speed)), size = 14.sp, color = palette.sub)
                }
            }
            Words(t.position(transfer.file, transfer.index, transfer.count), size = 14.sp, color = palette.sub, lines = 2)
        } else {
            Words(when (transfer.phase) { Phase.Connecting -> t.connecting; Phase.Saving -> t.saving; else -> t.waiting }, color = palette.sub)
        }
        if (transfer.pin.isNotEmpty() && transfer.phase == Phase.Waiting) Pin(transfer.pin)
        Action(t.stop, Modifier.align(Alignment.End), Look.Plain, onClick = actions::cancel)
    }
}

@Composable
private fun Pin(pin: String) {
    val palette = LocalPalette.current
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(palette.background).padding(16.dp, 13.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
        Words(LocalTexts.current.pin, size = 15.sp, color = palette.sub)
        Words("${pin.take(2)} ${pin.drop(2)}", size = 23.sp, bold = true)
    }
}

@Composable
private fun Incoming(request: Request, actions: Actions) {
    val t = LocalTexts.current
    val palette = LocalPalette.current
    Sheet(t.incoming(request.name), palette.orange, null) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(13.dp)) {
            Badge(Icons.device(request.os), true)
            Column(Modifier.weight(1f)) {
                Words(t.incoming(request.name), size = 19.sp, bold = true, lines = 2)
                Words("${t.andMore(request.files[0].name, request.files.size)} · ${t.size(request.total)}", size = 14.sp, color = palette.sub, lines = 2)
            }
        }
        Pin(request.pin)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Action(t.reject, Modifier.weight(1f), Look.Plain, tall = true) { actions.answer(false) }
            Action(t.accept, Modifier.weight(1f), tall = true) { actions.answer(true) }
        }
    }
}
