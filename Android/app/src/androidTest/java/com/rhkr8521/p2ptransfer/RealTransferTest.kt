package com.rhkr8521.p2ptransfer

import android.content.ContentValues
import android.content.Intent
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.provider.MediaStore
import android.util.Log
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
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
import java.security.MessageDigest

/** 진짜 기기에서 앱을 눌러 보며 PC와 주고받는다. tests/android_device.py가 PC 쪽을 맡아 실행한다. */
@OptIn(ExperimentalTestApi::class)
class RealTransferTest {
    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()
    private val arguments = InstrumentationRegistry.getArguments()
    private val resolver get() = compose.activity.contentResolver
    private val t = Texts.current()
    private val state get() = (compose.activity.application as App).model.state.value

    private fun tell(message: String) = Log.i("PeerSendTest", message)
    private fun wait(text: String, limit: Long = 40_000) = compose.waitUntilAtLeastOneExists(hasText(text), limit)
    private fun tab(text: String) = compose.onNode(hasText(text) and SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab)).performClick()
    private fun press(text: String) = compose.onNodeWithText(text).performClick()
    private fun digest(data: ByteArray) = MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it) }

    private fun share(name: String, body: ByteArray) {
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, ContentValues().apply { put(MediaStore.MediaColumns.DISPLAY_NAME, name) })!!
        resolver.openOutputStream(uri)!!.use { it.write(body) }
        compose.activity.runOnUiThread {
            compose.activity.startActivity(Intent(compose.activity, MainActivity::class.java).setAction(Intent.ACTION_SEND).setType("*/*").putExtra(Intent.EXTRA_STREAM, uri))
        }
        compose.waitUntilAtLeastOneExists(hasText(name.substringBefore('.'), substring = true), 20_000)
    }

    @Test
    fun exchangesFilesWithTheComputer() {
        val server = arguments.getString("server")
        val code = arguments.getString("code")
        assumeTrue(server != null && code != null)
        tab(t.settings)
        compose.onAllNodesWithText(t.change)[2].performClick()
        press(t.ownServer)
        compose.onNodeWithContentDescription(t.address).performTextInput(server!!)
        press(t.save)
        tab(t.send)
        tab(t.far)
        wait(t.myCode)
        tell("code ${state.tunnel.code}")

        for (way in listOf("tunnel", "direct")) { // PC가 터널로 한 번, 바로 한 번 보낸다
            wait(t.accept)
            tell("request")
            press(t.accept)
            wait(t.see, 90_000)
            press(t.see)
            compose.waitUntil(20_000) { state.received.size == if (way == "tunnel") 1 else 2 }
            val file = state.received.first()
            tab(t.send) // 알리고 나면 다음 요청이 와서 화면을 가린다
            tell("saved $way ${file.sender} ${digest(resolver.openInputStream(android.net.Uri.parse(file.uri))!!.readBytes())}")
        }

        share("from-phone.bin", ByteArray(20_000_003) { (it * 7).toByte() })
        compose.onNodeWithContentDescription(t.peerCode).performTextInput(code!!)
        press(t.connect)
        wait(t.sent("시험 PC", 1), 90_000)
        tell("sent ${digest(ByteArray(20_000_003) { (it * 7).toByte() })}")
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
        share("nearby.bin", ByteArray(5_000_000))
        wait("옆방 PC")
        press("옆방 PC")
        press(t.sendTo("옆방 PC"))
        runBlocking { withTimeout(20_000) { other.answer(other.request.filterNotNull().first().id, true) } }
        wait(t.sent("옆방 PC", 1))
        assertEquals(5_000_000, received.entries.single { it.key.startsWith("nearby") }.value)
        other.stop()
    }
}
