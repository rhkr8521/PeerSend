package com.rhkr8521.p2ptransfer.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.selects.onTimeout
import kotlinx.coroutines.selects.select
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.io.InputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.UUID

// 파일을 주고받는 일. 화면과 Android를 모르므로 PC에서도 그대로 시험할 수 있다.

const val PORT = 37021
private const val HELLO_TIMEOUT = 15_000L
private const val CANCEL_TIMEOUT = 2_000L
private const val STALL_TIMEOUT = 90_000L
private const val MAX_STRANGERS = 16 // 아직 무엇을 보낼지 말하지 않은 연결
private const val MAX_STRANGERS_PER_ADDRESS = 4
private const val SPARE_DISK = 200L * 1024 * 1024

data class Peer(val id: String, val name: String, val os: String, val addresses: List<InetAddress>, val port: Int)

/** 보낼 파일 */
class Outgoing(val name: String, val size: Long, val media: Boolean = false, val id: String = UUID.randomUUID().toString(), val open: () -> InputStream)

data class Request(val id: String, val name: String, val os: String, val remote: Boolean, val pin: String, val files: List<FileItem>, val total: Long)

enum class Phase { Connecting, Waiting, Moving, Saving }

data class Transfer(
    val sending: Boolean, val peer: String, val os: String, val phase: Phase, val count: Int, val total: Long,
    val pin: String = "", val index: Int = 0, val file: String = "", val done: Long = 0, val speed: Long = 0, val remaining: Long? = null,
)

/** error가 비어 있으면 성공 */
data class Finished(val sending: Boolean, val peer: String, val error: String, val count: Int)

/** 사용자에게 보여 줄 이유. 문장은 화면이 정한다. */
class Failure(val reason: String) : Exception(reason)

/** 받는 중인 파일 하나. finish() 전에는 다른 앱에 보이지 않는다. */
interface Part {
    fun write(data: ByteArray)
    fun finish(sender: String)
    fun discard()
}

interface Store {
    fun freeSpace(): Long
    fun create(file: FileItem): Part
}

private suspend fun <T : Any> within(limit: Long, work: suspend CoroutineScope.() -> T): T = withTimeoutOrNull(limit, work) ?: throw IOException("timeout")

class Engine(private val store: Store, private val os: String, private val name: () -> String, private val answerTimeout: Long = 120_000, private val spareDisk: Long = SPARE_DISK) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _request = MutableStateFlow<Request?>(null)
    private val _transfer = MutableStateFlow<Transfer?>(null)
    private val _finished = MutableSharedFlow<Finished>(extraBufferCapacity = 16)
    val request = _request.asStateFlow()
    val transfer = _transfer.asStateFlow()
    val finished = _finished.asSharedFlow()

    private val lock = Any()
    private var busy = false
    private var job: Job? = null
    private var answer: CompletableDeferred<Boolean>? = null
    private val strangers = HashMap<String, Int>()
    private var server: ServerSocket? = null

    // ===== 켜고 끄기 =====

    /** 같은 네트워크에서 받기 시작한다. 연 포트를 돌려준다. */
    fun listen(port: Int = PORT): Int {
        val socket = try {
            ServerSocket(port)
        } catch (_: IOException) {
            ServerSocket(0)
        }
        server = socket
        scope.launch(Dispatchers.IO) {
            while (!socket.isClosed) {
                val connection = try {
                    socket.accept()
                } catch (_: IOException) {
                    break
                }
                scope.launch {
                    val stream = try {
                        TcpStream(connection)
                    } catch (_: IOException) {
                        return@launch
                    }
                    receive(stream, connection.inetAddress.hostAddress ?: "?", false)
                }
            }
        }
        return socket.localPort
    }

    fun stopListening() {
        server?.close()
        server = null
    }

    suspend fun remote(stream: Stream) = receive(stream, "tunnel", true)

    fun cancel() {
        job?.cancel()
    }

    fun answer(id: String, accept: Boolean) {
        if (_request.value?.id == id) answer?.complete(accept)
    }

    private fun claim(): Boolean = synchronized(lock) { !busy.also { busy = true } }

    private fun finish(result: Finished?) {
        job = null
        _transfer.value = null
        synchronized(lock) { busy = false }
        result?.let(_finished::tryEmit)
    }

    private fun change(edit: (Transfer) -> Transfer) = _transfer.update { it?.let(edit) }

    private inner class Meter {
        private val marks = ArrayDeque(listOf(System.nanoTime() to 0L))
        private var done = 0L

        fun add(size: Int, total: Long) {
            done += size
            val now = System.nanoTime()
            if (now - marks.last().first < 200_000_000 && done < total) return
            marks.addLast(now to done)
            while (marks.size > 2 && now - marks.first().first > 4_000_000_000) marks.removeFirst() // 최근 4초의 속도
            val speed = ((done - marks.first().second) * 1e9 / maxOf(1, now - marks.first().first)).toLong()
            change { it.copy(done = done, speed = speed, remaining = if (speed > 0) (total - done) / speed else null) }
        }
    }

    private suspend fun hangUp(pipe: Pipe?, cancel: SecureChannel?) {
        if (cancel != null) {
            withTimeoutOrNull(CANCEL_TIMEOUT) {
                try {
                    cancel.send(JSONObject().put("t", "cancel"))
                    // 읽지 않은 것이 남은 채로 닫으면 연결이 강제로 끊기며 방금 보낸 취소도 사라진다
                    cancel.drain()
                } catch (_: IOException) {
                }
            }
        }
        pipe?.close()
    }

    // ===== 보내기 =====

    fun send(files: List<Outgoing>, peer: Peer) = start(files, peer.name, peer.os) { dial(peer) }

    fun send(files: List<Outgoing>, code: String, server: String, key: String) =
        start(files, "${code.take(3)} ${code.drop(3)}", "") {
            try {
                connectTunnel(server, key, code)
            } catch (error: TunnelException) {
                throw Failure(error.reason.takeIf { it in setOf("not_found", "busy", "too_many", "denied", "full") } ?: "connect")
            }
        }

    /** 주소가 여럿이면 동시에 걸어 먼저 되는 것을 쓴다. */
    private suspend fun dial(peer: Peer): Stream {
        val sockets = peer.addresses.map { Socket() }
        val results = Channel<Socket?>(Channel.UNLIMITED)
        sockets.zip(peer.addresses).forEach { (socket, address) ->
            scope.launch(Dispatchers.IO) {
                try {
                    socket.connect(InetSocketAddress(address, peer.port), 5000)
                    results.trySend(socket)
                } catch (_: Exception) {
                    results.trySend(null)
                }
            }
        }
        var winner: Socket? = null
        try {
            repeat(sockets.size) { winner = winner ?: results.receive() }
        } finally {
            sockets.forEach { if (it !== winner) runCatching { it.close() } }
        }
        return TcpStream(winner ?: throw Failure("connect"))
    }

    private fun start(files: List<Outgoing>, peer: String, system: String, connect: suspend () -> Stream) {
        if (files.isEmpty() || files.size > MAX_FILES) throw Failure("files")
        if (!claim()) throw Failure("busy")
        _transfer.value = Transfer(true, peer, system, Phase.Connecting, files.size, files.sumOf { it.size })
        job = scope.launch { send(files, connect) }
    }

    private suspend fun send(files: List<Outgoing>, connect: suspend () -> Stream) {
        var pipe: Pipe? = null
        var channel: SecureChannel? = null
        var reply: Deferred<JSONObject>? = null
        var error = ""
        try {
            val line = Pipe(connect()).also { pipe = it }
            val secure = within(HELLO_TIMEOUT) {
                startSender(line).also {
                    val list = JSONArray(files.map { file -> JSONObject().put("name", file.name).put("size", file.size) })
                    it.send(JSONObject().put("t", "offer").put("name", name()).put("os", os).put("files", list))
                }
            }
            channel = secure
            change { it.copy(pin = secure.pin, phase = Phase.Waiting) }
            val first = within(answerTimeout + 15_000) { secure.receiveJson() }
            if (first.text("t") != "accept") throw Failure(if (first.text("t") == "decline") declineReason(first) else "cancelled_by_peer")
            // 코드로 연결하면 상대가 수락한 뒤에야 이름을 안다
            change { it.copy(phase = Phase.Moving, peer = cleanLabel(first.text("name")).ifEmpty { it.peer }, os = knownSystem(first.text("os")).ifEmpty { it.os }) }
            val stopped = scope.async { secure.receiveJson() }.also { reply = it } // 보내는 동안 상대가 멈추는지 본다
            val meter = Meter()
            files.forEachIndexed { at, file ->
                change { it.copy(index = at + 1, file = file.name) }
                sendFile(secure, file, files.sumOf { it.size }, meter, stopped)
            }
            secure.send(JSONObject().put("t", "end"))
            change { it.copy(phase = Phase.Saving) }
            if (within(STALL_TIMEOUT) { stopped.await() }.text("t") != "saved") throw Failure("cancelled_by_peer")
        } catch (_: CancellationException) {
            error = "cancelled"
        } catch (failure: Failure) {
            error = failure.reason
        } catch (_: ProtocolException) {
            error = if (channel == null) "version" else "lost"
        } catch (_: IOException) {
            error = if (channel == null) "connect" else "lost"
            // 상대가 멈추고 끊은 것이면 그렇게 알린다
            val last = withTimeoutOrNull(1000) { runCatching { reply?.await() }.getOrNull() }
            if (last?.text("t") == "cancel") error = "cancelled_by_peer"
        } finally {
            withContext(NonCancellable) {
                reply?.cancel()
                hangUp(pipe, channel.takeIf { error == "cancelled" || error == "file" })
                finish(Finished(true, _transfer.value?.peer.orEmpty(), error, files.size))
            }
        }
    }

    private suspend fun sendFile(channel: SecureChannel, file: Outgoing, total: Long, meter: Meter, reply: Deferred<JSONObject>) {
        if (file.size == 0L) return
        val input = withContext(Dispatchers.IO) {
            try {
                file.open()
            } catch (_: Exception) {
                throw Failure("file")
            }
        }
        input.use {
            var left = file.size
            while (left > 0) {
                if (reply.isCompleted) {
                    reply.await() // 끊겼으면 여기서 IOException이 난다
                    throw Failure("cancelled_by_peer")
                }
                val chunk = ByteArray(minOf(CHUNK.toLong(), left).toInt())
                val size = withContext(Dispatchers.IO) {
                    try {
                        input.read(chunk)
                    } catch (_: Exception) {
                        -1
                    }
                }
                if (size <= 0) throw Failure("file") // 고른 뒤에 파일이 줄었거나 사라졌다
                within(STALL_TIMEOUT) { channel.send(DATA, chunk, size) }
                left -= size
                meter.add(size, total)
            }
        }
    }

    // ===== 받기 =====

    private suspend fun receive(stream: Stream, address: String, remote: Boolean) {
        val pipe = Pipe(stream)
        try {
            val welcome = synchronized(lock) {
                (strangers.values.sum() < MAX_STRANGERS && (strangers[address] ?: 0) < MAX_STRANGERS_PER_ADDRESS).also { if (it) strangers.merge(address, 1, Int::plus) }
            }
            if (!welcome) return
            val (channel, offer) = try {
                within(HELLO_TIMEOUT) { startReceiver(pipe).let { it to parseOffer(it.receiveJson()) } }
            } finally {
                synchronized(lock) { strangers.computeIfPresent(address) { _, count -> if (count > 1) count - 1 else null } }
            }
            consider(channel, offer, remote)
        } catch (_: IOException) {
        } finally {
            pipe.close()
        }
    }

    private fun decline(reason: String) = JSONObject().put("t", "decline").put("reason", reason)

    @OptIn(ExperimentalCoroutinesApi::class)
    private suspend fun consider(channel: SecureChannel, offer: Offer, remote: Boolean) {
        if (!claim()) return channel.send(decline("busy"))
        var result: Finished? = null
        try {
            val waiting = CompletableDeferred<Boolean>().also { answer = it }
            _request.value = Request(UUID.randomUUID().toString(), offer.name, offer.os, remote, channel.pin, offer.files, offer.total)
            // 답하기 전에 무엇이든 오면 취소했거나 규칙을 어긴 것이다. 내용은 보지 않고 끊는다
            val early = scope.async { channel.receive() }
            val reason = select {
                early.onJoin { "gone" }
                waiting.onAwait { if (it) "" else "declined" }
                onTimeout(answerTimeout) { "timeout" }
            }
            _request.value = null
            if (reason == "gone") {
                result = Finished(false, offer.name, "cancelled_by_peer", 0)
            } else if (reason.isNotEmpty()) {
                channel.send(decline(reason))
            } else if (withContext(Dispatchers.IO) { store.freeSpace() } < offer.total + spareDisk) {
                result = Finished(false, offer.name, "space", 0)
                channel.send(decline("space"))
            } else {
                _transfer.value = Transfer(false, offer.name, offer.os, Phase.Moving, offer.files.size, offer.total, channel.pin)
                // 중단은 저장만 멈추고, 취소를 알리고 끊는 일은 계속한다
                val saved = CompletableDeferred<Finished>()
                job = scope.launch { save(channel, offer, early, saved) }
                result = saved.await()
            }
        } finally {
            _request.value = null
            answer = null
            finish(result)
        }
    }

    private suspend fun save(channel: SecureChannel, offer: Offer, first: Deferred<Pair<Int, ByteArray>>, result: CompletableDeferred<Finished>) {
        var pending: Deferred<Pair<Int, ByteArray>>? = first
        var part: Part? = null
        var saved = 0
        var error = ""

        suspend fun next(): Pair<Int, ByteArray> {
            val (kind, body) = within(STALL_TIMEOUT) { pending?.await() ?: channel.receive() }
            pending = null
            if (kind == JSON) {
                val message = parseJson(body)
                if (message.text("t") == "cancel") throw Failure("cancelled_by_peer")
                if (message.text("t") != "end") throw ProtocolException("unexpected message")
            }
            return kind to body
        }

        suspend fun <T> disk(work: () -> T): T = withContext(Dispatchers.IO) {
            try {
                work()
            } catch (_: Exception) {
                throw Failure("disk")
            }
        }

        try {
            channel.send(JSONObject().put("t", "accept").put("name", name()).put("os", os))
            val meter = Meter()
            offer.files.forEachIndexed { at, file ->
                change { it.copy(index = at + 1, file = file.name) }
                // 만드는 도중에 멈춰도 만든 것을 잊지 않는다
                withContext(NonCancellable) { part = disk { store.create(file) } }
                var left = file.size
                while (left > 0) {
                    val (kind, body) = next()
                    if (kind != DATA || body.isEmpty() || body.size > left) throw ProtocolException("more or less data than promised")
                    disk { part?.write(body) }
                    left -= body.size
                    meter.add(body.size, offer.total)
                }
                withContext(NonCancellable) {
                    disk { part?.finish(offer.name) }
                    part = null
                    saved++
                }
            }
            if (next().first != JSON) throw ProtocolException("more data than promised")
            channel.send(JSONObject().put("t", "saved"))
        } catch (_: CancellationException) {
            error = "cancelled"
        } catch (failure: Failure) {
            error = failure.reason
        } catch (_: IOException) {
            error = "lost"
        }
        withContext(NonCancellable) {
            part?.let { withContext(Dispatchers.IO) { runCatching(it::discard) } }
            if (error == "cancelled" || error == "disk") hangUp(null, channel)
            result.complete(Finished(false, offer.name, if (saved < offer.files.size) error else "", saved))
        }
    }

    /** 시험이 끝날 때 쓴다. */
    fun stop() = runBlocking {
        stopListening()
        scope.coroutineContext[Job]?.cancelAndJoin()
    }
}
