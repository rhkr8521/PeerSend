package com.rhkr8521.p2ptransfer.core

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.json.JSONArray
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.net.InetAddress
import java.net.ServerSocket
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import kotlin.random.Random

/** 진짜 PC 엔진(tests/peer.py)과 주고받는다. PEERSEND_PYTHON이 없으면 건너뛴다. */
class EngineTest {
    @get:Rule
    val temporary = TemporaryFolder()
    private val root = generateSequence(File("").absoluteFile) { it.parentFile }.first { File(it, "tests/peer.py").exists() }
    private val python = System.getenv("PEERSEND_PYTHON")
    private val cleanups = ArrayList<() -> Unit>()
    private val finished = Channel<Finished>(Channel.UNLIMITED)
    private lateinit var inbox: File
    private lateinit var phone: Engine

    private class FolderStore(val folder: File, val space: Long = Long.MAX_VALUE) : Store {
        override fun freeSpace() = space
        override fun create(file: FileItem) = object : Part {
            val path = File.createTempFile("part", null, folder)
            val output = path.outputStream()
            override fun write(data: ByteArray) = output.write(data)
            override fun finish(sender: String) {
                output.close()
                path.renameTo(File(folder, file.name))
            }

            override fun discard() {
                output.close()
                path.delete()
            }
        }
    }

    private inner class Pc(vararg options: String) {
        val inbox: File = temporary.newFolder()
        private val process = ProcessBuilder(python, "$root/tests/peer.py", inbox.path, *options).redirectError(ProcessBuilder.Redirect.INHERIT).start()
        private val events = LinkedBlockingQueue<JSONObject>()

        init {
            thread(isDaemon = true) { process.inputStream.bufferedReader().forEachLine { events.add(JSONObject(it)) } }
            cleanups += { process.destroyForcibly().waitFor() }
        }

        val port = next("ready").getInt("port")
        val peer = Peer("pc", "서재 PC", "windows", listOf(InetAddress.getByName("192.0.2.1"), InetAddress.getLoopbackAddress()), port)

        fun next(name: String): JSONObject {
            while (true) {
                val event = events.poll(20, TimeUnit.SECONDS) ?: error("no $name from the computer")
                if (event.getString("event") == name) return event
            }
        }

        fun tell(order: JSONObject) = process.outputStream.run { write("$order\n".toByteArray()); flush() }
        fun answer(accept: Boolean) = tell(JSONObject().put("answer", accept))
        fun send(files: List<File>, port: Int) = tell(JSONObject().put("send", JSONArray(files.map { it.path })).put("port", port))
    }

    @Before
    fun start() {
        assumeTrue(python != null)
        inbox = temporary.newFolder()
        phone = engine(FolderStore(inbox))
    }

    private fun engine(store: Store = FolderStore(temporary.newFolder()), answerTimeout: Long = 20_000) = Engine(store, "android", { "내 휴대폰" }, answerTimeout).also { engine ->
        CoroutineScope(Dispatchers.Unconfined).launch { engine.finished.collect { finished.send(it) } }
        cleanups.add(engine::stop)
    }

    @After
    fun stop() = cleanups.forEach { it() }

    private fun file(name: String, size: Int) = File(temporary.newFolder(), name).apply { writeBytes(Random.nextBytes(size)) }
    private fun outgoing(file: File) = Outgoing(file.name, file.length()) { file.inputStream() }
    private fun test(work: suspend CoroutineScope.() -> Unit) = runBlocking { withTimeout(60_000, work) }
    private fun contents(folder: File) = folder.listFiles()!!.associate { it.name to it.readBytes().contentHashCode() }

    private fun relay(key: String = ""): String {
        val binary = System.getenv("PEERSEND_TUNNEL_BIN")
        assumeTrue(binary != null)
        val port = ServerSocket(0).use { it.localPort }
        val builder = ProcessBuilder(binary, "serve").redirectErrorStream(true).redirectOutput(File("/dev/null"))
        builder.environment().putAll(mapOf("LISTEN" to "127.0.0.1:$port", "TLS" to "off", "ACCESS_KEY" to key, "RUNTIME_DIRECTORY" to temporary.newFolder().path))
        val process = builder.start()
        cleanups += { process.destroyForcibly().waitFor() }
        while (runCatching { java.net.Socket("127.0.0.1", port).close() }.isFailure) Thread.sleep(20)
        return "127.0.0.1:$port"
    }

    @Test
    fun sendsToTheComputer() = test {
        val pc = Pc()
        val files = listOf(file("큰 사진.jpg", 5_000_001), file("빈 파일", 0), file("a.txt", 10))
        phone.send(files.map(::outgoing), pc.peer)
        val request = pc.next("request").getJSONObject("value")
        assertEquals("내 휴대폰", request.getString("name"))
        assertEquals("android", request.getString("os"))
        assertEquals(request.getString("pin"), phone.transfer.first { it?.phase == Phase.Waiting }?.pin)
        pc.answer(true)
        assertEquals(Finished(true, "시험 PC", "", 3), finished.receive())
        assertEquals(files.associate { it.name to it.readBytes().contentHashCode() }, contents(pc.inbox))
    }

    @Test
    fun receivesFromTheComputer() = test {
        val pc = Pc()
        val files = listOf(file("회의록.docx", 3_000_000), file("빈 파일", 0))
        pc.send(files, phone.listen(0))
        val request = phone.request.filterNotNull().first()
        assertEquals(listOf("시험 PC", "회의록.docx", 3_000_000L), listOf(request.name, request.files[0].name, request.total))
        assertEquals(request.pin, pc.next("pin").getString("value"))
        assertEquals(0, inbox.list()!!.size) // 누르기 전에는 아무것도 만들지 않는다
        phone.answer(request.id, true)
        assertEquals(Finished(false, "시험 PC", "", 2), finished.receive())
        assertEquals("", pc.next("finished").getString("error"))
        assertEquals(files.associate { it.name to it.readBytes().contentHashCode() }, contents(inbox))
    }

    @Test
    fun declines() = test {
        val pc = Pc()
        phone.send(listOf(outgoing(file("a", 10))), pc.peer)
        pc.next("request")
        pc.answer(false)
        assertEquals("declined", finished.receive().error)
        val port = phone.listen(0)
        pc.send(listOf(file("a", 10)), port)
        phone.answer(phone.request.filterNotNull().first().id, false)
        assertEquals("declined", pc.next("finished").getString("error"))
        assertEquals(0, inbox.list()!!.size)
    }

    @Test
    fun answersWhenThereIsNoSpaceOrNobody() = test {
        val pc = Pc()
        pc.send(listOf(file("a", 10)), engine(FolderStore(temporary.newFolder(), 1000)).also { phone = it }.listen(0))
        phone.answer(phone.request.filterNotNull().first().id, true)
        assertEquals("space", pc.next("finished").getString("error"))
        assertEquals("space", finished.receive().error)
        pc.send(listOf(file("a", 10)), engine(answerTimeout = 200).listen(0))
        assertEquals("timeout", pc.next("finished").getString("error"))
    }

    @Test
    fun stopsWhenEitherSideStops() = test {
        val pc = Pc()
        val big = file("big", 300_000_000)
        for (mine in listOf(true, false)) {
            phone.send(listOf(outgoing(big)), pc.peer)
            pc.next("request")
            pc.answer(true)
            phone.transfer.first { it != null && it.done > 1_000_000 }
            if (mine) phone.cancel() else pc.tell(JSONObject().put("cancel", true))
            assertEquals(if (mine) "cancelled" else "cancelled_by_peer", finished.receive().error)
            assertEquals(if (mine) "cancelled_by_peer" else "cancelled", pc.next("finished").getString("error"))
        }
        val port = phone.listen(0)
        for (mine in listOf(true, false)) {
            pc.send(listOf(big), port)
            phone.answer(phone.request.filterNotNull().first().id, true)
            phone.transfer.first { it != null && it.done > 1_000_000 }
            if (mine) phone.cancel() else pc.tell(JSONObject().put("cancel", true))
            assertEquals(if (mine) "cancelled" else "cancelled_by_peer", finished.receive().error)
            assertEquals(if (mine) "cancelled_by_peer" else "cancelled", pc.next("finished").getString("error"))
        }
        assertEquals(0, inbox.list()!!.size + pc.inbox.list()!!.size) // 받다 만 것은 지운다
    }

    @Test
    fun connectsThroughTheTunnel() = test {
        val server = relay("비밀 키")
        val pc = Pc(server, "비밀 키")
        val code = pc.next("code").getString("value")
        val photo = file("제주도.jpg", 8_000_000)
        phone.send(listOf(outgoing(photo)), "000000".takeIf { it != code } ?: "111111", server, "비밀 키")
        assertEquals("not_found", finished.receive().error)
        phone.send(listOf(outgoing(photo)), code, server, "틀린 키")
        assertEquals("denied", finished.receive().error)
        phone.send(listOf(outgoing(photo)), code, server, "비밀 키")
        assertTrue(pc.next("request").getJSONObject("value").getBoolean("remote"))
        pc.answer(true)
        assertEquals(Finished(true, "시험 PC", "", 1), finished.receive())
        assertArrayEquals(photo.readBytes(), File(pc.inbox, photo.name).readBytes())

        val states = Channel<TunnelState>(Channel.UNLIMITED)
        val listener = TunnelListener(CoroutineScope(Dispatchers.Default), server, "비밀 키", { states.trySend(it) }, phone::remote)
        listener.start()
        pc.tell(JSONObject().put("send", JSONArray(listOf(photo.path))).put("code", states.receive().code))
        val request = phone.request.filterNotNull().first()
        assertTrue(request.remote)
        phone.answer(request.id, true)
        assertEquals(Finished(false, "시험 PC", "", 1), finished.receive())
        assertArrayEquals(photo.readBytes(), File(inbox, photo.name).readBytes())
        listener.stop()
    }

    @Test
    fun failsClearly() = test {
        val pc = Pc()
        phone.send(listOf(outgoing(file("a", 10))), pc.peer.copy(port = ServerSocket(0).use { it.localPort }))
        assertEquals("connect", finished.receive().error)
        val shrunk = file("a", 1_000_000)
        phone.send(listOf(Outgoing("a", 2_000_000) { shrunk.inputStream() }), pc.peer)
        pc.next("request")
        pc.answer(true)
        assertEquals("file", finished.receive().error)
        assertEquals("cancelled_by_peer", pc.next("finished").getString("error"))
        phone.send(listOf(outgoing(shrunk)), pc.peer)
        assertFalse(runCatching { phone.send(listOf(outgoing(shrunk)), pc.peer) }.isSuccess)
    }
}
