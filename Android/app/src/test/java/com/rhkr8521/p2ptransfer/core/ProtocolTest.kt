package com.rhkr8521.p2ptransfer.core

import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.io.PipedInputStream
import java.io.PipedOutputStream
import java.math.BigInteger
import java.nio.ByteBuffer
import java.security.KeyFactory
import java.security.interfaces.ECPrivateKey
import java.security.interfaces.ECPublicKey
import java.security.spec.ECPrivateKeySpec
import java.util.concurrent.atomic.AtomicInteger

class ProtocolTest {
    private fun hex(value: String) = value.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
    private fun hex(value: ByteArray) = value.joinToString("") { "%02x".format(it) }

    private class Memory(private val input: PipedInputStream, private val output: PipedOutputStream) : Stream {
        var change: (Int, ByteArray) -> ByteArray = { _, data -> data }
        private val count = AtomicInteger()
        override fun read(size: Int) = ByteArray(size).also { java.io.DataInputStream(input).readFully(it) }
        override fun write(data: ByteArray) = output.run { write(change(count.getAndIncrement(), data)); flush() }
        override fun skip() = Unit
        override fun close() = output.close()
    }

    private fun pair(): Pair<Memory, Memory> {
        val (a, b) = PipedInputStream(1 shl 22) to PipedInputStream(1 shl 22)
        return Memory(a, PipedOutputStream(b)) to Memory(b, PipedOutputStream(a))
    }

    @Test
    fun sameValuesAsTheComputer() {
        val v = JSONObject(generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "tests/vectors.json") }.first { it.exists() }.readText())
        val curve = (Crypto.newKey().public as ECPublicKey).params
        fun private(name: String) = KeyFactory.getInstance("EC").generatePrivate(ECPrivateKeySpec(BigInteger(v.getString(name), 16), curve)) as ECPrivateKey
        assertEquals(v.getString("sender_public"), hex(Crypto.publicBytes(Crypto.parsePublic(hex(v.getString("sender_public"))))))
        assertEquals(v.getString("commit"), hex(Crypto.commitment(hex(v.getString("sender_public")), hex(v.getString("sender_nonce")))))
        val messages = v.getJSONArray("messages")
        val transcript = (0 until messages.length()).map { messages.getString(it).toByteArray() }.fold(ByteArray(0)) { all, body -> all + ByteBuffer.allocate(4).putInt(body.size).array() + body }
        for ((mine, theirs) in listOf("sender_private" to "receiver_public", "receiver_private" to "sender_public")) {
            val keys = Crypto.derive(private(mine), hex(v.getString(theirs)), transcript)
            assertEquals(listOf("sender_key", "receiver_key", "pin").map(v::getString), listOf(hex(keys.sender), hex(keys.receiver), keys.pin))
        }
        val (one, two) = pair()
        val records = v.getJSONArray("sender_records")
        runBlocking {
            val channel = SecureChannel(Pipe(one), hex(v.getString("sender_key")), hex(v.getString("receiver_key")), "")
            for (at in 0 until records.length()) records.getJSONObject(at).run {
                channel.send(getInt("type"), hex(getString("body")))
                assertEquals(getString("wire"), hex(two.read(getString("wire").length / 2)))
            }
        }
        val names = v.getJSONArray("filenames")
        for (at in 0 until names.length()) names.getJSONArray(at).run { assertEquals(getString(1), cleanFilename(getString(0))) }
    }

    @Test
    fun bothSidesAgree() = runBlocking {
        val (one, two) = pair()
        val receiving = async { startReceiver(Pipe(two)) }
        val sender = startSender(Pipe(one))
        val receiver = receiving.await()
        assertEquals(sender.pin, receiver.pin)
        sender.send(JSONObject().put("t", "안녕"))
        assertEquals("안녕", receiver.receiveJson().text("t"))
        receiver.send(DATA, ByteArray(MAX_PLAIN - 1))
        assertEquals(MAX_PLAIN - 1, sender.receive().second.size)
        two.change = { _, data -> data.also { it[it.size - 1] = (it.last() + 1).toByte() } }
        receiver.send(DATA, byteArrayOf(1))
        assertThrows(ProtocolException::class.java) { runBlocking { sender.receive() } }
        Unit
    }

    @Test
    fun noticesSomeoneInTheMiddle() {
        // 세 번째 메시지에서 공개키를 바꾸면 처음에 약속한 값과 달라진다
        val (one, two) = pair()
        val other = java.util.Base64.getEncoder().encodeToString(Crypto.publicBytes(Crypto.newKey().public as ECPublicKey))
        one.change = { at, data ->
            if (at != 1) data else JSONObject(String(data, 4, data.size - 4)).put("key", other).toString().toByteArray().let { ByteBuffer.allocate(4 + it.size).putInt(it.size).put(it).array() }
        }
        runBlocking {
            val receiving = async { runCatching { startReceiver(Pipe(two)) } }
            runCatching { startSender(Pipe(one)) }
            assertEquals("bad commitment", receiving.await().exceptionOrNull()?.message)
        }
    }

    @Test
    fun refusesBadKeys() {
        val good = Crypto.publicBytes(Crypto.newKey().public as ECPublicKey)
        for (bad in listOf(ByteArray(65), good.copyOf().also { it[0] = 2 }, good.copyOf().also { it[64] = (it[64] + 1).toByte() }, byteArrayOf(4) + ByteArray(64) { -1 }, good.copyOf(64))) {
            assertThrows(ProtocolException::class.java) { Crypto.parsePublic(bad) }
        }
    }

    @Test
    fun filenamesStayInsideTheFolder() {
        for (raw in listOf("../../etc/passwd", "..\\..\\x.exe", "/abs", "C:\\Windows\\a.txt", "..", ".", "", " ", "a/..", "\u0000", "a\u0000b", "nul", "COM1.txt", "con .txt", "x".repeat(5000), "가".repeat(500) + ".jpg", "a:b", "file.txt:stream", "\ud800")) {
            val name = cleanFilename(raw)
            assertTrue(raw, name.isNotEmpty() && name.none { it in "/\\:\u0000" } && !name.startsWith(".") && name.toByteArray().size <= 205)
        }
        assertEquals("사진_exegpj", cleanFilename("사진_exe\u202egpj."))
        assertEquals("내휴대폰", cleanLabel("  내\n휴대폰\u200b "))
    }

    @Test
    fun refusesBadOffers() {
        fun offer(files: Any?) = JSONObject().put("t", "offer").put("files", files)
        fun item(size: Any?) = JSONArray(listOf(JSONObject().put("name", "a").put("size", size)))
        for (bad in listOf(null, JSONArray(), JSONArray(listOf("a")), JSONArray(listOf(JSONObject())), item(-1), item(1.5), item(true), item("1"), item(1L shl 60), item(Double.NaN.toString()),
            JSONArray(List(2) { JSONObject().put("name", "a").put("size", 1L shl 50) }), JSONArray(List(1001) { JSONObject().put("name", "a").put("size", 1) }))) {
            assertThrows(ProtocolException::class.java) { parseOffer(offer(bad)) }
        }
        assertThrows(ProtocolException::class.java) { parseJson("[".repeat(100_000).toByteArray()) }
        assertThrows(ProtocolException::class.java) { parseJson("{\"a\":".repeat(100_000).toByteArray()) }
        assertEquals("?", parseOffer(offer(item(1))).name)
    }

    @Test
    fun serverAddresses() {
        assertEquals("a.example.com", cleanServer(" https://A.example.com/path "))
        assertEquals("a.example.com:8443", cleanServer("wss://a.example.com:8443"))
        for (bad in listOf("", "a.com:", "user@a.com", "a..com", "a.com:0", "a.com:99999", "-a.com", "a b.com", "한글.com", "a.com?x")) assertNull(bad, cleanServer(bad))
        assertFalse(knownSystem("<b>").isNotEmpty())
    }
}
