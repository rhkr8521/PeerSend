package com.rhkr8521.p2ptransfer

import android.content.ContentValues
import android.content.Intent
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.Uri
import android.provider.MediaStore
import android.util.Log
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.test.platform.app.InstrumentationRegistry
import com.rhkr8521.p2ptransfer.core.Engine
import com.rhkr8521.p2ptransfer.core.FileItem
import com.rhkr8521.p2ptransfer.core.Part
import com.rhkr8521.p2ptransfer.core.Store
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import java.io.InputStream
import java.io.OutputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.security.DigestInputStream
import java.security.MessageDigest
import kotlin.concurrent.thread

/** 진짜 기기에서 앱을 눌러 보며 PC와 주고받는다. tests/android_device.py가 PC 쪽을 맡아 실행한다. */
class RealTransferTest {
    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()
    private val arguments = InstrumentationRegistry.getArguments()
    private val resolver get() = compose.activity.contentResolver
    private val t = Texts.current()
    private val model get() = (compose.activity.application as App).model
    private val state get() = model.state.value

    private fun tell(message: String) = Log.i("PeerSendTest", message)
    private fun wait(text: String, limit: Long = 40_000, part: Boolean = false) = wait(hasText(text, part), limit)
    private fun wait(what: SemanticsMatcher, limit: Long = 40_000) = explained(what.description) {
        compose.waitUntil(limit) {
            try {
                compose.onAllNodes(what).fetchSemanticsNodes().isNotEmpty()
            } catch (_: IllegalStateException) { // 화면이 바뀌는 동안에는 잠깐 아무것도 없다
                false
            }
        }
    }

    /** 기다려도 나오지 않으면 그때 앱이 무엇을 하고 있었는지 남긴다. */
    private fun explained(what: String, work: () -> Unit) = try {
        work()
    } catch (error: Throwable) {
        state.run { tell("stuck waiting for $what: transfer=$transfer request=${request?.id} notice=$notice adding=$adding files=${files.size} received=${received.size} tunnel=$tunnel") }
        for ((thread, frames) in Thread.getAllStackTraces()) {
            if (thread.name == "main" || frames.any { "rhkr8521" in it.className }) tell("stuck ${thread.name} ${thread.state}: ${frames.take(14).joinToString(" < ") { "${it.className.substringAfterLast('.')}.${it.methodName}:${it.lineNumber}" }}")
        }
        throw error
    }

    private fun press(what: SemanticsMatcher) {
        wait(what)
        compose.onNode(what).performClick()
    }

    private fun tab(text: String) = press(hasText(text) and SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab))
    private fun press(text: String) = press(hasText(text))

    /** 메모리가 적은 기기에서도 시험할 수 있게 조금씩 읽는다. */
    private fun digest(input: InputStream) = MessageDigest.getInstance("SHA-256").let { hash ->
        input.use { DigestInputStream(it, hash).copyTo(object : OutputStream() {
            override fun write(byte: Int) = Unit
            override fun write(data: ByteArray, from: Int, size: Int) = Unit
        }) }
        hash.digest().joinToString("") { "%02x".format(it) }
    }

    private fun share(name: String, size: Int): Uri {
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, ContentValues().apply { put(MediaStore.MediaColumns.DISPLAY_NAME, name) })!!
        resolver.openOutputStream(uri)!!.buffered().use { out -> repeat(size) { out.write(it * 7) } }
        compose.activity.runOnUiThread {
            compose.activity.startActivity(Intent(compose.activity, MainActivity::class.java).setAction(Intent.ACTION_SEND).setType("*/*").putExtra(Intent.EXTRA_STREAM, uri))
        }
        wait(name.substringBefore('.'), 60_000, part = true) // 막 켠 기기는 파일을 늦게 열어 줄 때가 있다
        compose.waitUntil(20_000) { !state.adding }
        return uri
    }

    /** 앱은 암호화하지 않은 서버를 자기 기기 안에서만 쓴다. 기기 안의 주소를 PC로 이어 준다. */
    private fun bridge(port: Int, host: String) {
        val local = ServerSocket(port, 50, InetAddress.getByName("127.0.0.1"))
        thread(isDaemon = true) {
            while (true) {
                val inside = local.accept()
                val outside = Socket(host, port)
                for ((from, to) in listOf(inside to outside, outside to inside)) thread(isDaemon = true) {
                    runCatching { from.getInputStream().copyTo(to.getOutputStream()) }
                    runCatching { to.close() }
                    runCatching { from.close() }
                }
            }
        }
    }

    @Test
    fun exchangesFilesWithTheComputer() {
        val server = arguments.getString("server")
        val code = arguments.getString("code")
        assumeTrue(server != null && code != null)
        arguments.getString("host")?.let { bridge(server!!.substringAfter(':').toInt(), it) }
        tab(t.settings)
        compose.onAllNodesWithText(t.change)[2].performClick()
        press(t.ownServer)
        compose.onNodeWithContentDescription(t.address).performTextInput(server!!)
        press(t.save)
        tab(t.send)
        tab(t.far)
        wait(t.myCode)
        tell("code ${state.tunnel.code} ${model.port}") // 37021을 다른 앱이 쓰고 있으면 다른 포트를 연다

        var last: String? = null
        for (way in listOf("tunnel", "direct")) { // PC가 터널로 한 번, 바로 한 번 보낸다
            wait(t.accept)
            tell("request")
            press(t.accept)
            wait(t.see, 90_000)
            press(t.see)
            explained("the saved file") { compose.waitUntil(20_000) { state.received.firstOrNull().let { it != null && it.uri != last } } }
            val file = state.received.first()
            last = file.uri
            tab(t.send) // 알리고 나면 다음 요청이 와서 화면을 가린다
            tell("saved $way ${file.sender} ${digest(resolver.openInputStream(Uri.parse(file.uri))!!)}")
        }

        val sent = share("from-phone.bin", 20_000_003)
        compose.onNodeWithContentDescription(t.peerCode).performTextInput(code!!)
        press(t.connect)
        wait(t.sent("시험 PC", 1), 90_000)
        tell("sent ${digest(resolver.openInputStream(sent)!!)}")
    }

    /** 같은 네트워크의 기기가 목록에 나타나고, 골라서 보낼 수 있다. */
    @Test
    fun findsANearbyDevice() {
        val received = HashMap<String, Int>()
        val other = Engine(object : Store {
            override fun freeSpace() = Long.MAX_VALUE
            override fun create(file: FileItem) = object : Part {
                private var size = 0
                override fun write(data: ByteArray) { size += data.size }
                override fun finish(sender: String) { received[file.name] = size }
                override fun discard() = Unit
            }
        }, "windows", { "옆방 PC" })
        val manager = compose.activity.getSystemService(NsdManager::class.java)
        val info = NsdServiceInfo().apply {
            serviceName = "00000000000000aa"
            serviceType = "_peersend._tcp"
            port = other.listen(0)
            mapOf("v" to "2", "id" to serviceName, "n" to "옆방 PC", "os" to "windows").forEach(::setAttribute)
        }
        manager.registerService(info, NsdManager.PROTOCOL_DNS_SD, object : NsdManager.RegistrationListener {
            override fun onServiceRegistered(info: NsdServiceInfo) = Unit
            override fun onRegistrationFailed(info: NsdServiceInfo, error: Int) { tell("registration failed $error") }
            override fun onServiceUnregistered(info: NsdServiceInfo) = Unit
            override fun onUnregistrationFailed(info: NsdServiceInfo, error: Int) = Unit
        })
        share("nearby.bin", 5_000_000)
        wait("옆방 PC")
        press("옆방 PC")
        press(t.sendTo("옆방 PC"))
        runBlocking { withTimeout(20_000) { other.answer(other.request.filterNotNull().first().id, true) } }
        wait(t.sent("옆방 PC", 1))
        assertEquals(5_000_000, received.entries.single { it.key.startsWith("nearby") }.value)
        other.stop()
    }
}
