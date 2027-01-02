package com.rhkr8521.p2ptransfer

import android.app.Application
import android.net.Uri
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.ProcessLifecycleOwner
import com.rhkr8521.p2ptransfer.core.Engine
import com.rhkr8521.p2ptransfer.core.Failure
import com.rhkr8521.p2ptransfer.core.Finished
import com.rhkr8521.p2ptransfer.core.MAX_FILES
import com.rhkr8521.p2ptransfer.core.Outgoing
import com.rhkr8521.p2ptransfer.core.Peer
import com.rhkr8521.p2ptransfer.core.Request
import com.rhkr8521.p2ptransfer.core.Transfer
import com.rhkr8521.p2ptransfer.core.TunnelListener
import com.rhkr8521.p2ptransfer.core.TunnelState
import com.rhkr8521.p2ptransfer.core.cleanServer
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class State(
    val name: String = "",
    val peers: List<Peer> = emptyList(),
    val remote: Boolean = true,
    val ownServer: String = "",
    val hasKey: Boolean = false,
    val tunnel: TunnelState = TunnelState(),
    val files: List<Outgoing> = emptyList(),
    val adding: Boolean = false,
    val request: Request? = null,
    val transfer: Transfer? = null,
    val notice: Finished? = null,
    val received: List<Received> = emptyList(),
    val folder: String = "",
    val notifications: Boolean = true,
    val update: Boolean = false,
)

/** 화면이 할 수 있는 일 */
interface Actions {
    fun pick(photos: Boolean) {}
    fun removeFile(id: String) {}
    fun clearFiles() {}
    fun search() {}
    fun send(peer: Peer) {}
    fun send(code: String) {}
    fun answer(accept: Boolean) {}
    fun cancel() {}
    fun closeNotice() {}
    fun open(file: Received) {}
    fun share(files: Collection<Received>) {}
    fun delete(files: Collection<Received>) {}
    fun refreshReceived() {}
    fun rename(name: String) {}
    fun pickFolder() {}
    fun turnOnNotifications() {}
    fun setRemote(on: Boolean) {}

    /** key가 null이면 저장된 키를 그대로 쓴다. 주소가 틀리면 false */
    fun setServer(address: String, key: String?): Boolean = true
    fun openLink(address: String) {}
    fun update() {}
}

class App : Application() {
    val model by lazy { Model(this) }
}

/** 화면이 바뀌거나 사라져도 남아 있는 상태 */
class Model(private val app: App) : DefaultLifecycleObserver {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val preferences = Preferences(app)
    private val files = Files(app, preferences) { scope.launch { refreshReceived() } }
    private val engine = Engine(files, "android", { preferences.name })
    private val discovery = Discovery(app, { preferences.name }, "android") { peers -> scope.launch { _state.update { it.copy(peers = peers) } } }
    private val notifications = Notifications(app)
    private val _state = MutableStateFlow(State())
    val state = _state.asStateFlow()
    private var listener: TunnelListener? = null
    internal var port = 0
        private set
    private var leaving: Job? = null
    private var visible = false
    private var sending = emptySet<Outgoing>()

    init {
        showSettings()
        files.clearCopies()
        scope.launch {
            engine.request.collect { request ->
                _state.update { it.copy(request = request, notice = if (request != null) null else it.notice) }
                if (request != null && !visible) notifications.ask(request) else notifications.clearRequest()
            }
        }
        scope.launch {
            engine.transfer.collect { transfer ->
                if (transfer != null && _state.value.transfer == null) TransferService.start(app)
                _state.update { it.copy(transfer = transfer) }
            }
        }
        scope.launch {
            engine.finished.collect { result ->
                if (result.sending && result.error.isEmpty()) _state.update { state -> state.copy(files = state.files - sending) } // 보내는 동안 더한 파일은 남긴다
                _state.update { it.copy(notice = result) }
                if (!visible) notifications.finished(result)
            }
        }
        refreshReceived()
        ProcessLifecycleOwner.get().lifecycle.addObserver(this)
    }

    private fun showSettings() = _state.update {
        it.copy(name = preferences.name, remote = preferences.remote, ownServer = preferences.ownServer, hasKey = preferences.key.isNotEmpty(), folder = files.folderLabel)
    }

    // ===== 켜고 끄기 =====

    override fun onStart(owner: LifecycleOwner) {
        visible = true
        leaving?.cancel()
        notifications.clear()
        _state.update { it.copy(notifications = notifications.allowed) }
        if (port == 0) {
            port = engine.listen()
            discovery.start(port)
        }
        startTunnel()
        listener?.retry()
    }

    /** 사진을 고르거나 다른 앱을 잠깐 볼 때는 그대로 두고, 오래 떠나 있으면 끈다. 꺼진 기기가 목록에 남지 않게 한다. */
    override fun onStop(owner: LifecycleOwner) {
        visible = false
        leaving = scope.launch {
            delay(120_000)
            engine.transfer.first { it == null }
            engine.request.first { it == null }
            engine.stopListening()
            discovery.stop()
            listener?.stop()
            _state.update { it.copy(tunnel = TunnelState()) }
            port = 0
        }
    }

    private fun startTunnel() {
        if (!preferences.remote) return
        val current = listener ?: TunnelListener(scope, preferences.server, preferences.key, { tunnel -> _state.update { it.copy(tunnel = tunnel) } }) { engine.remote(it) }.also { listener = it }
        current.start()
    }

    private fun restartTunnel() {
        listener?.stop()
        listener = null
        _state.update { it.copy(tunnel = TunnelState()) }
        startTunnel()
        showSettings()
    }

    // ===== 보내기 =====

    private var adding = 0

    fun add(uris: List<Uri>) {
        if (uris.isEmpty()) return
        adding++
        _state.update { it.copy(adding = true, notice = null) }
        scope.launch {
            val known = _state.value.files.map { it.id }.toSet()
            val added = withContext(Dispatchers.IO) { uris.distinct().filter { it.toString() !in known }.take(MAX_FILES + 1).map(files::outgoing) }
            val list = _state.value.files + added.filterNotNull()
            adding--
            val problem = if (list.size > MAX_FILES) "files" else if (null in added) "file" else null
            _state.update { it.copy(adding = adding > 0, files = list.take(MAX_FILES), notice = problem?.let { reason -> Finished(true, "", reason, 0) }) }
        }
    }

    fun removeFile(id: String) = _state.update { state -> state.copy(files = state.files.filter { it.id != id }) }

    fun clearFiles() {
        _state.update { it.copy(files = emptyList()) }
        files.clearCopies()
    }

    fun search() {
        if (port != 0) discovery.start(port)
    }

    private fun send(start: () -> Unit) {
        _state.update { it.copy(notice = null) }
        try {
            start()
            sending = _state.value.files.toSet()
        } catch (failure: Failure) {
            _state.update { it.copy(notice = Finished(true, "", failure.reason, 0)) }
        }
    }

    fun send(peer: Peer) = send {
        engine.send(_state.value.files, peer)
        scope.launch { if (engine.finished.first().error == "connect") discovery.forget(peer.id) }
    }

    fun send(code: String) = send {
        if (code == _state.value.tunnel.code) throw Failure("own_code")
        engine.send(_state.value.files, code, preferences.server, preferences.key)
    }

    fun answer(accept: Boolean) {
        _state.value.request?.let { engine.answer(it.id, accept) }
    }

    fun cancel() = engine.cancel()
    fun closeNotice() = _state.update { it.copy(notice = null) }

    // ===== 받은 파일 =====

    fun refreshReceived() {
        scope.launch {
            val list = withContext(Dispatchers.IO) {
                files.forgetMissing()
                files.received()
            }
            _state.update { it.copy(received = list) }
        }
    }

    fun delete(list: Collection<Received>) {
        scope.launch {
            withContext(Dispatchers.IO) { files.delete(list) }
            refreshReceived()
        }
    }

    // ===== 설정 =====

    fun rename(name: String) {
        preferences.name = name
        showSettings()
        search()
    }

    fun setFolder(uri: String) {
        preferences.folder = uri
        showSettings()
    }

    fun setRemote(on: Boolean) {
        preferences.remote = on
        restartTunnel()
    }

    fun setServer(address: String, key: String?): Boolean {
        val server = if (address.isBlank()) "" else cleanServer(address) ?: return false
        if (server != preferences.ownServer && key == null) preferences.key = "" // 다른 서버에 이 키를 보내지 않는다
        preferences.ownServer = server
        if (key != null) preferences.key = key.trim()
        restartTunnel()
        return true
    }

    fun setUpdate() = _state.update { it.copy(update = true) }

    fun shouldAskForNotifications(): Boolean = (!notifications.allowed && !preferences.askedForNotifications).also { if (it) preferences.askedForNotifications = true }
    fun checkNotifications() = _state.update { it.copy(notifications = notifications.allowed) }
}
