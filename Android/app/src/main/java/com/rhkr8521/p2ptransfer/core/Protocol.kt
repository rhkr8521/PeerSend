package com.rhkr8521.p2ptransfer.core

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONException
import org.json.JSONObject
import java.io.DataInputStream
import java.io.EOFException
import java.io.IOException
import java.math.BigInteger
import java.net.Socket
import java.nio.ByteBuffer
import java.security.KeyFactory
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.interfaces.ECPrivateKey
import java.security.interfaces.ECPublicKey
import java.security.spec.ECFieldFp
import java.security.spec.ECGenParameterSpec
import java.security.spec.ECPoint
import java.security.spec.ECPublicKeySpec
import java.text.Normalizer
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyAgreement
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

// PeerSend 통신 방식 v2 (docs/protocol.md). 상대가 보낸 값은 모두 믿지 않는다.

const val VERSION = 2
const val MAX_HELLO = 4096
const val MAX_PLAIN = 1024 * 1024
const val CHUNK = 256 * 1024
const val MAX_FILES = 1000
const val MAX_SIZE = 1L shl 50
const val JSON = 1
const val DATA = 2
val SYSTEMS = setOf("windows", "macos", "linux", "android", "ios", "ipados")
private val DECLINES = setOf("declined", "busy", "space", "timeout")

/** 상대가 규칙을 어겼다. 연결을 끊는다. */
class ProtocolException(message: String) : IOException(message)

/** 바이트가 차례대로 오가는 연결. close()는 기다리던 읽기와 쓰기도 끝낸다. */
interface Stream {
    fun read(size: Int): ByteArray
    fun write(data: ByteArray)

    /** 들어와 있는 것을 버린다. 연결이 끝났으면 예외를 낸다. */
    fun skip()
    fun close()
}

class TcpStream(private val socket: Socket) : Stream {
    private val input = DataInputStream(socket.getInputStream().buffered(64 * 1024))
    private val output = socket.getOutputStream()

    init {
        socket.tcpNoDelay = true
    }

    override fun read(size: Int) = ByteArray(size).also(input::readFully)
    override fun write(data: ByteArray) = output.write(data)
    override fun skip() {
        if (input.read(ByteArray(64 * 1024)) < 0) throw EOFException()
    }

    override fun close() {
        runCatching { socket.close() }
    }
}

/**
 * 읽기와 쓰기를 뒤에서 차례대로 한다. 기다리던 쪽이 그만둬도 시작한 일은 끝까지 하므로,
 * 보내던 중에 멈춰도 그다음에 보내는 취소가 반쯤 보낸 묶음과 섞이지 않는다.
 */
class Pipe(private val stream: Stream) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val reading = Mutex()
    private val writing = Mutex()

    suspend fun <T> read(work: (Stream) -> T): T = scope.async { reading.withLock { work(stream) } }.await()
    suspend fun write(work: (Stream) -> Unit) = scope.async { writing.withLock { work(stream) } }.await()

    fun close() = stream.close()
}

// ===== 암호화 시작 =====

object Crypto {
    private val random = SecureRandom()
    private val curve = (newKey().public as ECPublicKey).params
    private val prime = (curve.curve.field as ECFieldFp).p

    fun random(size: Int) = ByteArray(size).also(random::nextBytes)
    fun sha256(vararg parts: ByteArray): ByteArray = MessageDigest.getInstance("SHA-256").run { parts.forEach(::update); digest() }

    fun newKey(): KeyPair = KeyPairGenerator.getInstance("EC").run { initialize(ECGenParameterSpec("secp256r1"), SecureRandom()); generateKeyPair() }

    private fun fixed(value: BigInteger): ByteArray = value.toByteArray().let { bytes ->
        ByteArray(32).also { bytes.copyInto(it, maxOf(0, 32 - bytes.size), maxOf(0, bytes.size - 32)) }
    }

    fun publicBytes(key: ECPublicKey) = byteArrayOf(4) + fixed(key.w.affineX) + fixed(key.w.affineY)

    fun parsePublic(bytes: ByteArray): ECPublicKey {
        if (bytes.size != 65 || bytes[0] != 4.toByte()) throw ProtocolException("bad key")
        val x = BigInteger(1, bytes.copyOfRange(1, 33))
        val y = BigInteger(1, bytes.copyOfRange(33, 65))
        // 곡선 위의 점인지 직접 확인한다. 기기에 따라 검사하지 않는 구현이 있다
        val right = x.pow(3).add(curve.curve.a.multiply(x)).add(curve.curve.b).mod(prime)
        if (x >= prime || y >= prime || y.pow(2).mod(prime) != right) throw ProtocolException("bad key")
        return KeyFactory.getInstance("EC").generatePublic(ECPublicKeySpec(ECPoint(x, y), curve)) as ECPublicKey
    }

    fun commitment(public: ByteArray, nonce: ByteArray) = sha256("PeerSend v2 commit".toByteArray(), public, nonce)

    private fun hmac(key: ByteArray, vararg parts: ByteArray): ByteArray =
        Mac.getInstance("HmacSHA256").run { init(SecretKeySpec(key, "HmacSHA256")); parts.forEach(::update); doFinal() }

    class Keys(val sender: ByteArray, val receiver: ByteArray, val pin: String)

    fun derive(key: ECPrivateKey, peer: ByteArray, transcript: ByteArray): Keys {
        val secret = KeyAgreement.getInstance("ECDH").run { init(key); doPhase(parsePublic(peer), true); generateSecret() }
        val extracted = hmac(sha256(transcript), secret)
        fun expand(info: String, size: Int) = hmac(extracted, info.toByteArray(), byteArrayOf(1)).copyOf(size)
        val pin = (ByteBuffer.wrap(expand("PeerSend v2 pin", 4)).int.toLong() and 0xffffffffL) % 10000
        return Keys(expand("PeerSend v2 sender", 32), expand("PeerSend v2 receiver", 32), pin.toString().padStart(4, '0'))
    }
}

private fun b64(value: ByteArray) = Base64.getEncoder().encodeToString(value)

private fun frame(message: JSONObject): ByteArray {
    val body = message.toString().toByteArray()
    return ByteBuffer.allocate(4 + body.size).putInt(body.size).put(body).array()
}

private fun readHello(stream: Stream): Pair<ByteArray, JSONObject> {
    val head = stream.read(4)
    val size = ByteBuffer.wrap(head).int
    if (size !in 1..MAX_HELLO) throw ProtocolException("bad hello size")
    val body = stream.read(size)
    return head + body to parseJson(body)
}

fun parseJson(body: ByteArray): JSONObject = try {
    JSONObject(String(body, Charsets.UTF_8))
} catch (_: JSONException) {
    throw ProtocolException("bad json")
} catch (_: StackOverflowError) {
    throw ProtocolException("bad json")
}

fun JSONObject.text(name: String): String = opt(name) as? String ?: ""

private fun JSONObject.bytes(name: String, size: Int): ByteArray {
    val value = try {
        Base64.getDecoder().decode(text(name))
    } catch (_: IllegalArgumentException) {
        throw ProtocolException("bad $name")
    }
    return value.takeIf { it.size == size } ?: throw ProtocolException("bad $name")
}

class SecureChannel(private val pipe: Pipe, sendKey: ByteArray, receiveKey: ByteArray, val pin: String) {
    private val sendKey = SecretKeySpec(sendKey, "AES")
    private val receiveKey = SecretKeySpec(receiveKey, "AES")
    private val seal = Cipher.getInstance("AES/GCM/NoPadding")
    private val open = Cipher.getInstance("AES/GCM/NoPadding")
    private var sent = 0L
    private var received = 0L

    private fun nonce(count: Long) = GCMParameterSpec(128, ByteBuffer.allocate(12).putInt(0).putLong(count).array())

    suspend fun send(kind: Int, body: ByteArray, size: Int = body.size) = pipe.write { stream ->
        seal.init(Cipher.ENCRYPT_MODE, sendKey, nonce(sent++))
        val plain = ByteArray(1 + size)
        plain[0] = kind.toByte()
        body.copyInto(plain, 1, 0, size)
        val record = ByteBuffer.allocate(4 + plain.size + 16).putInt(plain.size + 16)
        seal.doFinal(ByteBuffer.wrap(plain), record)
        stream.write(record.array())
    }

    suspend fun send(message: JSONObject) {
        val body = message.toString().toByteArray()
        require(body.size < MAX_PLAIN)
        send(JSON, body)
    }

    /** (종류, 내용) */
    suspend fun receive(): Pair<Int, ByteArray> = pipe.read { stream ->
        val size = ByteBuffer.wrap(stream.read(4)).int
        if (size !in 17..MAX_PLAIN + 16) throw ProtocolException("bad record size")
        val sealed = stream.read(size)
        open.init(Cipher.DECRYPT_MODE, receiveKey, nonce(received++))
        val plain = try {
            open.doFinal(sealed)
        } catch (_: java.security.GeneralSecurityException) {
            throw ProtocolException("bad record")
        }
        if (plain[0].toInt() != JSON && plain[0].toInt() != DATA) throw ProtocolException("bad record type")
        plain[0].toInt() to plain.copyOfRange(1, plain.size)
    }

    suspend fun receiveJson(): JSONObject {
        val (kind, body) = receive()
        if (kind != JSON) throw ProtocolException("unexpected data")
        return parseJson(body)
    }

    /** 상대가 닫을 때까지 들어오는 것을 버린다. */
    suspend fun drain(): Unit = pipe.read { stream ->
        try {
            while (true) stream.skip()
        } catch (_: IOException) {
        }
    }
}

suspend fun startSender(pipe: Pipe): SecureChannel {
    val key = withContext(Dispatchers.Default) { Crypto.newKey() }
    val nonce = Crypto.random(32)
    val public = Crypto.publicBytes(key.public as ECPublicKey)
    val first = frame(JSONObject().put("peersend", VERSION).put("commit", b64(Crypto.commitment(public, nonce))))
    pipe.write { it.write(first) }
    val (second, reply) = pipe.read(::readHello)
    if (reply.opt("peersend") != VERSION) throw ProtocolException("different version")
    val peer = reply.bytes("key", 65)
    reply.bytes("nonce", 32)
    val third = frame(JSONObject().put("key", b64(public)).put("nonce", b64(nonce)))
    val keys = Crypto.derive(key.private as ECPrivateKey, peer, first + second + third)
    pipe.write { it.write(third) }
    return SecureChannel(pipe, keys.sender, keys.receiver, keys.pin)
}

suspend fun startReceiver(pipe: Pipe): SecureChannel {
    val (first, hello) = pipe.read(::readHello)
    if (hello.opt("peersend") != VERSION) throw ProtocolException("different version")
    val commit = hello.bytes("commit", 32)
    val key = withContext(Dispatchers.Default) { Crypto.newKey() }
    val second = frame(JSONObject().put("peersend", VERSION).put("key", b64(Crypto.publicBytes(key.public as ECPublicKey))).put("nonce", b64(Crypto.random(32))))
    pipe.write { it.write(second) }
    val (third, reveal) = pipe.read(::readHello)
    val peer = reveal.bytes("key", 65)
    if (!MessageDigest.isEqual(Crypto.commitment(peer, reveal.bytes("nonce", 32)), commit)) throw ProtocolException("bad commitment")
    val keys = Crypto.derive(key.private as ECPrivateKey, peer, first + second + third)
    return SecureChannel(pipe, keys.receiver, keys.sender, keys.pin)
}

// ===== 상대가 보낸 이름과 목록 =====

data class FileItem(val name: String, val size: Long)
data class Offer(val name: String, val os: String, val files: List<FileItem>) {
    val total = files.sumOf { it.size }
}

private fun String.utf8Prefix(limit: Int): String {
    var used = 0
    var at = 0
    while (at < length) {
        val point = codePointAt(at)
        used += when {
            point < 0x80 -> 1
            point < 0x800 -> 2
            point < 0x10000 -> 3
            else -> 4
        }
        if (used > limit) break
        at += Character.charCount(point)
    }
    return substring(0, at)
}

private val HIDDEN = setOf(Character.CONTROL, Character.FORMAT, Character.SURROGATE, Character.LINE_SEPARATOR, Character.PARAGRAPH_SEPARATOR).map { it.toInt() }

/** 화면에 보여 줄 이름. 제어 문자와 글자 방향을 바꾸는 문자를 없앤다. */
fun cleanLabel(value: String, limit: Int = 60): String = buildString {
    value.take(1000).codePoints().forEach { if (Character.getType(it) !in HIDDEN) appendCodePoint(it) }
}.trim().utf8Prefix(limit).trim()

private val RESERVED = setOf("con", "prn", "aux", "nul") + (1..9).flatMap { listOf("com$it", "lpt$it") }

/** 어느 운영체제에서도 저장 폴더를 벗어나지 않는 파일 이름 */
fun cleanFilename(value: String): String {
    val last = value.takeLast(1000).replace('\\', '/').substringAfterLast('/')
    val name = Normalizer.normalize(cleanLabel(last, 4000), Normalizer.Form.NFC).map { if (it in "<>:\"|?*") '_' else it }.joinToString("").trim(' ', '.')
    var stem = name.substringBeforeLast('.', name)
    var suffix = name.substringAfterLast('.', "")
    if (suffix.toByteArray().size > 20) {
        stem = name
        suffix = ""
    }
    stem = stem.utf8Prefix(180).trimEnd(' ', '.').ifEmpty { "file" }
    if (stem.substringBefore('.').trim().lowercase() in RESERVED) stem = "_$stem"
    return if (suffix.isEmpty()) stem else "$stem.$suffix"
}

fun knownSystem(value: String): String = if (value in SYSTEMS) value else ""

fun parseOffer(message: JSONObject): Offer {
    val files = message.optJSONArray("files")
    if (message.text("t") != "offer" || files == null || files.length() !in 1..MAX_FILES) throw ProtocolException("bad offer")
    val clean = List(files.length()) { at ->
        val item = files.optJSONObject(at) ?: throw ProtocolException("bad file")
        val size = when (val value = item.opt("size")) {
            is Int -> value.toLong()
            is Long -> value
            else -> -1
        }
        if (size !in 0..MAX_SIZE) throw ProtocolException("bad file size")
        FileItem(cleanFilename(item.text("name")), size)
    }
    return Offer(cleanLabel(message.text("name")).ifEmpty { "?" }, knownSystem(message.text("os")), clean).also {
        if (it.total > MAX_SIZE) throw ProtocolException("bad file size")
    }
}

fun declineReason(message: JSONObject): String = message.text("reason").takeIf { it in DECLINES } ?: "declined"
