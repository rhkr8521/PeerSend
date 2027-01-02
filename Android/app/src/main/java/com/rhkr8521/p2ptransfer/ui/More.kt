package com.rhkr8521.p2ptransfer.ui

import android.graphics.Bitmap
import android.util.LruCache
import android.util.Size
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.net.toUri
import com.rhkr8521.p2ptransfer.Actions
import com.rhkr8521.p2ptransfer.BuildConfig
import com.rhkr8521.p2ptransfer.Received
import com.rhkr8521.p2ptransfer.State
import com.rhkr8521.p2ptransfer.Texts
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

// ===== 받은 파일 =====

private val thumbnails = LruCache<String, Bitmap>(120)

private fun dayName(day: LocalDate, today: LocalDate, t: Texts) = when (day) {
    today -> t.today
    today.minusDays(1) -> t.yesterday
    else -> day.format(DateTimeFormatter.ofLocalizedDate(FormatStyle.LONG).withLocale(t.locale))
}

@Composable
fun ReceivedScreen(state: State, actions: Actions, show: ((@Composable () -> Unit)?) -> Unit) {
    val palette = LocalPalette.current
    val t = LocalTexts.current
    var kind by rememberSaveable { mutableIntStateOf(0) }
    var selecting by remember { mutableStateOf(false) }
    var chosen by remember { mutableStateOf(emptySet<String>()) }
    LaunchedEffect(Unit) { actions.refreshReceived() }
    BackHandler(selecting) { selecting = false }
    val files = state.received.filter { kind == 0 || it.media == (kind == 1) }
    val picked = files.filter { it.uri in chosen }
    val tap = { file: Received -> if (selecting) chosen = if (file.uri in chosen) chosen - file.uri else chosen + file.uri else actions.open(file) }
    val hold = { file: Received ->
        if (!selecting) {
            selecting = true
            chosen = setOf(file.uri)
        }
    }
    Column(Modifier.fillMaxSize().padding(20.dp, 14.dp), Arrangement.spacedBy(14.dp)) {
        Title(t.received) {
            if (files.isNotEmpty()) Link(if (selecting) t.cancel else t.select) {
                selecting = !selecting
                chosen = emptySet()
            }
        }
        Segments(listOf(t.all, t.photo, t.document), kind) { kind = it }
        if (files.isEmpty()) {
            Card(Modifier.weight(1f), PaddingValues(0.dp)) { Empty(t.nothing, Modifier.weight(1f)) }
        } else {
            val zone = ZoneId.systemDefault()
            val today = LocalDate.now(zone)
            LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                for ((day, list) in files.groupBy { Instant.ofEpochMilli(it.time).atZone(zone).toLocalDate() }) {
                    item { Words(dayName(day, today, t), Modifier.padding(top = 2.dp), bold = true) }
                    items(list.filter { it.media }.chunked(3)) { row ->
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            for (file in row) Tile(file, selecting, file.uri in chosen, Modifier.weight(1f), { tap(file) }) { hold(file) }
                            repeat(3 - row.size) { Spacer(Modifier.weight(1f)) }
                        }
                    }
                    items(list.filter { !it.media }) { Document(it, selecting, it.uri in chosen, { tap(it) }) { hold(it) } }
                }
            }
        }
        if (selecting) Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(10.dp, Alignment.End), Alignment.CenterVertically) {
            Words(t.count(picked.size), Modifier.weight(1f), 15.sp, color = palette.sub)
            Action(t.delete, look = Look.Danger, enabled = picked.isNotEmpty()) {
                show {
                    Sheet(t.delete, onClose = { show(null) }) {
                        Words(t.deleteAll(picked.size), size = 18.sp, bold = true)
                        Buttons(t.cancel, t.delete, Look.Danger, { show(null) }) {
                            actions.delete(picked)
                            selecting = false
                            show(null)
                        }
                    }
                }
            }
            Action(t.share, enabled = picked.isNotEmpty()) { actions.share(picked) }
        }
    }
}

@Composable
private fun Mark(on: Boolean, modifier: Modifier = Modifier) {
    val palette = LocalPalette.current
    Box(modifier.size(24.dp).clip(CircleShape).background(palette.card).padding(2.dp).clip(CircleShape).background(if (on) palette.blue else palette.line), Alignment.Center) {
        if (on) Icon(Icons.check, null, Modifier.size(15.dp), palette.onBlue)
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun Tile(file: Received, selecting: Boolean, on: Boolean, modifier: Modifier, onTap: () -> Unit, onHold: () -> Unit) {
    val palette = LocalPalette.current
    val context = LocalContext.current
    val picture by produceState(thumbnails.get(file.uri), file.uri) {
        if (value == null) value = withContext(Dispatchers.IO) {
            runCatching { context.contentResolver.loadThumbnail(file.uri.toUri(), Size(360, 360), null) }.getOrNull()?.also { thumbnails.put(file.uri, it) }
        }
    }
    Box(modifier.aspectRatio(1f).clip(RoundedCornerShape(12.dp)).background(palette.blueSoft).combinedClickable(onClick = onTap, onLongClick = onHold).semantics {
        contentDescription = file.name
        if (selecting) selected = on
    }, Alignment.Center) {
        val image = picture
        if (image != null) Image(image.asImageBitmap(), null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        val video = file.type.startsWith("video/")
        if (image == null || video) Icon(if (video) Icons.video else Icons.image, null, Modifier.size(28.dp), if (image == null) palette.blue else androidx.compose.ui.graphics.Color.White)
        if (selecting) Mark(on, Modifier.align(Alignment.TopEnd).padding(6.dp))
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun Document(file: Received, selecting: Boolean, on: Boolean, onTap: () -> Unit, onHold: () -> Unit) {
    val t = LocalTexts.current
    Card(Modifier.clip(RoundedCornerShape(14.dp)).combinedClickable(onClick = onTap, onLongClick = onHold).semantics { if (selecting) selected = on }, PaddingValues(14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(13.dp)) {
            Badge(Icons.file)
            Labels(file.name, listOf(t.size(file.size), file.sender).filter { it.isNotEmpty() }.joinToString(" · "))
            if (selecting) Mark(on)
        }
    }
}

// ===== 설정 =====

@Composable
private fun androidx.compose.foundation.layout.ColumnScope.Buttons(no: String, yes: String, look: Look = Look.Main, onNo: () -> Unit, onYes: () -> Unit) =
    Row(Modifier.align(Alignment.End), Arrangement.spacedBy(10.dp)) {
        Action(no, look = Look.Plain, onClick = onNo)
        Action(yes, look = look, onClick = onYes)
    }

@Composable
private fun Setting(title: String, detail: String? = null, trailing: @Composable () -> Unit = {}) =
    Row(Modifier.fillMaxWidth().heightIn(min = 64.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
        Labels(title, detail)
        trailing()
    }

@Composable
fun SettingsScreen(state: State, actions: Actions, show: ((@Composable () -> Unit)?) -> Unit) {
    val palette = LocalPalette.current
    val t = LocalTexts.current
    val inside = PaddingValues(start = 16.dp, top = 4.dp, end = 10.dp, bottom = 4.dp)
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp, 14.dp), Arrangement.spacedBy(14.dp)) {
        Title(t.settings)
        if (state.update) Card(padding = inside) { Setting(t.newVersion) { Link(t.update, onClick = actions::update) } }
        Card(padding = inside) {
            Setting(t.name, state.name) { Link(t.change) { show { NameSheet(state.name, actions) { show(null) } } } }
            Setting(t.folder, state.folder) { Link(t.change, onClick = actions::pickFolder) }
            Setting(t.notify) {
                if (state.notifications) Words(t.on, Modifier.padding(end = 8.dp), 15.sp, color = palette.sub) else Link(t.turnOn, onClick = actions::turnOnNotifications)
            }
        }
        Card(padding = inside) {
            Setting(t.remote) {
                Switch(
                    state.remote, actions::setRemote, Modifier.semantics { contentDescription = t.remote },
                    colors = SwitchDefaults.colors(checkedThumbColor = palette.onBlue, checkedTrackColor = palette.blue, uncheckedThumbColor = palette.sub, uncheckedTrackColor = palette.background, uncheckedBorderColor = palette.line),
                )
            }
            if (state.remote) Setting(t.server, state.ownServer.ifEmpty { t.publicServer }) { Link(t.change) { show { ServerSheet(state, actions) { show(null) } } } }
        }
        Card(padding = inside) {
            Setting(t.version) { Words(BuildConfig.VERSION_NAME, Modifier.padding(end = 8.dp), 15.sp, color = palette.sub) }
            Setting(t.privacy) { Link(t.see) { actions.openLink(t.privacyLink) } }
            Setting(t.licenses) { Link(t.see) { show { Licenses(actions) { show(null) } } } }
        }
    }
}

@Composable
private fun NameSheet(current: String, actions: Actions, close: () -> Unit) {
    val t = LocalTexts.current
    var name by remember { mutableStateOf(current) }
    Sheet(t.name, onClose = close) {
        Field(t.name, name) { name = it.take(60) }
        Buttons(t.cancel, t.save, onNo = close) {
            actions.rename(name)
            close()
        }
    }
}

@Composable
private fun ServerSheet(state: State, actions: Actions, close: () -> Unit) {
    val t = LocalTexts.current
    var own by remember { mutableStateOf(state.ownServer.isNotEmpty()) }
    var address by remember { mutableStateOf(state.ownServer) }
    var key by remember { mutableStateOf<String?>(null) }
    var wrong by remember { mutableStateOf(false) }
    Sheet(t.server, onClose = close) {
        Words(t.server, size = 20.sp, bold = true)
        Segments(listOf(t.publicServer, t.ownServer), if (own) 1 else 0) { own = it == 1 }
        if (own) {
            Field(t.address, address, "tunnel.example.com", KeyboardOptions(keyboardType = KeyboardType.Uri, autoCorrectEnabled = false)) {
                address = it.take(300)
                wrong = false
            }
            if (wrong) Words(t.error("server"), size = 14.sp, color = LocalPalette.current.bad)
            Field(t.key, key.orEmpty(), if (state.hasKey && key == null) t.keySaved else t.noKey, KeyboardOptions(keyboardType = KeyboardType.Password), PasswordVisualTransformation()) { key = it.take(200) }
        }
        Buttons(t.cancel, t.save, onNo = close) {
            if (if (own) address.isNotBlank() && actions.setServer(address, key) else actions.setServer("", "")) close() else wrong = true
        }
    }
}

private val libraries = listOf(
    "AndroidX, Jetpack Compose" to "https://developer.android.com/jetpack/androidx", "Kotlin, kotlinx.coroutines" to "https://kotlinlang.org", "OkHttp, Okio" to "https://square.github.io/okhttp/",
)

@Composable
private fun Licenses(actions: Actions, close: () -> Unit) {
    val t = LocalTexts.current
    Sheet(t.licenses, onClose = close) {
        Words(t.licenses, size = 20.sp, bold = true)
        for ((name, address) in libraries) Setting(name, "Apache License 2.0") { Link(t.see) { actions.openLink(address) } }
        Setting("Apache License 2.0") { Link(t.see) { actions.openLink("https://www.apache.org/licenses/LICENSE-2.0") } }
        Action(t.close, Modifier.align(Alignment.End), Look.Plain, onClick = close)
    }
}
