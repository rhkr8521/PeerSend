package com.rhkr8521.p2ptransfer.core

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlin.random.Random

// 멀리 있는 기기와 이어 주는 터널 서버의 클라이언트 (docs/protocol.md 5번)

const val PUBLIC_SERVER = "tunnel.peersend.rhkr8521.com"
private const val MAX_MESSAGE = 1024 * 1024 + 64

/** reason은 서버가 보낸 error 값이거나 connect */
class TunnelException(val reason: String) : IOException(reason)

private val client by lazy {
    OkHttpClient.Builder().connectTimeout(15, TimeUnit.SECONDS).readTimeout(0, TimeUnit.SECONDS).pingInterval(30, TimeUnit.SECONDS).build()
}

private const val LABEL = "[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"

/** tunnel.example.com 또는 tunnel.example.com:8443. 쓸 수 없으면 null */
fun cleanServer(value: String): String? {
    val host = value.trim().lowercase().replace(Regex("^[a-z]+://"), "").substringBefore('/')
    val name = host.substringBefore(':')
    val port = host.substringAfter(':', "1")
    return host.takeIf { name.length <= 253 && Regex("$LABEL(\\.$LABEL)*").matches(name) && Regex("[0-9]{1,5}").matches(port) && port.toInt() in 1..65535 }
}

/** OkHttp가 부르는 일을 읽고 쓰는 연결로 바꾼다. 읽지 않으면 서버도 더 보내지 않는다. */
private class Socket(server: String, hello: JSONObject) : WebSocketListener(), Stream {
    val texts = Channel<String>(64)
    private val opened = CompletableDeferred<Unit>()
    private val arrived = ArrayBlockingQueue<ByteString>(8)
    private var buffer = ByteString.EMPTY
    private var at = 0
    @Volatile private var closed = false
    private val socket: WebSocket

    init {
        // 암호화하지 않은 연결은 이 기기 안에서 시험할 때만 쓴다
        val local = Regex("""(localhost|127\.0\.0\.1)(:\d+)?""").matches(server)
        socket = client.newWebSocket(Request.Builder().url("${if (local) "http" else "https"}://$server/v2").build(), this)
        socket.send(hello.toString())
    }

    override fun onOpen(webSocket: WebSocket, response: Response) {
        opened.complete(Unit)
    }

    override fun onMessage(webSocket: WebSocket, text: String) {
        if (texts.trySend(text).isFailure) close()
    }

    override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
        if (bytes.size > MAX_MESSAGE) return close()
        while (!closed && !arrived.offer(bytes, 200, TimeUnit.MILLISECONDS)) Unit
    }

    override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
        socket.close(1000, null)
        ended("connect")
    }

    override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) = ended(if (response?.code == 429) "too_many" else "connect")

    private fun ended(reason: String) {
        closed = true
        opened.completeExceptionally(TunnelException(reason))
        texts.close(TunnelException(reason))
    }

    suspend fun expect(kind: String, limit: Long): JSONObject {
        val reply = withTimeoutOrNull(limit) {
            opened.await()
            texts.receive()
        } ?: throw TunnelException("connect")
        val message = try {
            parseJson(reply.toByteArray())
        } catch (_: ProtocolException) {
            throw TunnelException("connect")
        }
        if (message.text("t") != kind) throw TunnelException(message.text("error").ifEmpty { "connect" })
        return message
    }

    private fun next(): Boolean {
        while (at >= buffer.size) {
            buffer = arrived.poll(200, TimeUnit.MILLISECONDS) ?: if (closed && arrived.isEmpty()) return false else continue
            at = 0
        }
        return true
    }

    override fun read(size: Int): ByteArray {
        val result = ByteArray(size)
        var filled = 0
        while (filled < size) {
            if (!next()) throw IOException("connection closed")
            val count = minOf(size - filled, buffer.size - at)
            buffer.copyInto(at, result, filled, count)
            at += count
            filled += count
        }
        return result
    }

    override fun skip() {
        if (!next()) throw IOException("connection closed")
        at = buffer.size
    }

    override fun write(data: ByteArray) {
        for (start in data.indices step 1024 * 1024) {
            while (socket.queueSize() > 2 * 1024 * 1024 && !closed) Thread.sleep(2)
            if (closed || !socket.send(data.toByteString(start, minOf(1024 * 1024, data.size - start)))) throw IOException("connection closed")
        }
    }

    override fun close() {
        closed = true
        arrived.clear()
        socket.close(1000, null) // 보내던 것을 마저 보내고 닫는다
    }
}

private suspend fun joined(server: String, hello: JSONObject): Stream {
    val socket = Socket(server, hello)
    try {
        socket.expect("joined", 25_000)
    } catch (error: Throwable) {
        socket.close()
        throw error
    }
    return socket
}

suspend fun connectTunnel(server: String, key: String, code: String): Stream =
    joined(server, JSONObject().put("t", "connect").put("key", key).put("code", code))

data class TunnelState(val code: String? = null, val error: String = "")

/** 서버에 연결해 두고 내 코드로 들어오는 요청을 받는다. */
class TunnelListener(
    private val scope: CoroutineScope,
    private val server: String,
    private val key: String,
    private val changed: (TunnelState) -> Unit,
    private val incoming: suspend (Stream) -> Unit,
) {
    private var resume = ""
    private var job: Job? = null
    private val joins = AtomicInteger()
    private val hurry = Channel<Unit>(Channel.CONFLATED)

    fun start() {
        if (job == null) job = scope.launch { run() }
    }

    /** 다시 start()하면 2분 안에는 같은 코드를 쓴다. */
    fun stop() {
        job?.cancel()
        job = null
    }

    /** 다음 시도를 기다리는 중이면 바로 한다. */
    fun retry() {
        hurry.trySend(Unit)
    }

    private suspend fun run() {
        var wait = 1000L
        while (true) {
            var error = "connect"
            val socket = Socket(server, JSONObject().put("t", "listen").put("key", key).put("resume", resume))
            try {
                val ready = socket.expect("ready", 30_000)
                val code = ready.text("code")
                if (!Regex("""\d{6}""").matches(code)) throw TunnelException("connect")
                resume = ready.text("resume")
                wait = 1000
                changed(TunnelState(code))
                for (text in socket.texts) {
                    val message = parseJson(text.toByteArray())
                    if (message.text("t") == "incoming") join(message.text("id"))
                }
            } catch (failure: TunnelException) {
                error = failure.reason
            } catch (_: IOException) {
            } finally {
                socket.close()
            }
            changed(TunnelState(error = if (wait > 1000 || error != "connect") error else ""))
            // 키가 틀리면 자주 다시 해도 소용없고, 서버가 이 주소를 막을 수 있다
            hurry.tryReceive()
            withTimeoutOrNull(((if (error == "denied") 300_000 else wait) * Random.nextDouble(0.8, 1.2)).toLong()) { hurry.receive() }
            wait = minOf(wait * 2, 60_000)
        }
    }

    private fun join(id: String) {
        if (joins.get() >= 8) return
        joins.incrementAndGet()
        scope.launch { // 전송 중에 서버 연결이 끊겨도 이미 시작한 전송은 계속한다
            val stream = try {
                joined(server, JSONObject().put("t", "join").put("id", id))
            } catch (_: TunnelException) {
                null
            } finally {
                joins.decrementAndGet()
            }
            if (stream != null) incoming(stream)
        }
    }
}
