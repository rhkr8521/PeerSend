package com.rhkr8521.p2ptransfer.ui

import android.app.Application
import android.graphics.Bitmap
import android.graphics.Canvas
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import com.rhkr8521.p2ptransfer.Actions
import com.rhkr8521.p2ptransfer.Received
import com.rhkr8521.p2ptransfer.State
import com.rhkr8521.p2ptransfer.core.FileItem
import com.rhkr8521.p2ptransfer.core.Finished
import com.rhkr8521.p2ptransfer.core.Outgoing
import com.rhkr8521.p2ptransfer.core.Peer
import com.rhkr8521.p2ptransfer.core.Phase
import com.rhkr8521.p2ptransfer.core.Request
import com.rhkr8521.p2ptransfer.core.Transfer
import com.rhkr8521.p2ptransfer.core.TunnelState
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

private const val PHONE = "ko-w390dp-h844dp-440dpi"

/** 화면을 그리고 눌러 본다. PEERSEND_SHOTS에 폴더를 넣으면 그림을 남긴다. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(application = Application::class, sdk = [35], qualifiers = PHONE)
class ScreensTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()
    private val log = ArrayList<String>()
    private val actions = object : Actions {
        override fun send(peer: Peer) { log += "send ${peer.id}" }
        override fun send(code: String) { log += "code $code" }
        override fun answer(accept: Boolean) { log += "answer $accept" }
        override fun cancel() { log += "cancel" }
        override fun rename(name: String) { log += "name $name" }
        override fun delete(files: Collection<Received>) { log += "delete ${files.size}" }
        override fun setServer(address: String, key: String?) = (address == "my.example.com").also { log += "server $address $key" }
    }
    private val peers = listOf(Peer("a", "서재 PC", "windows", emptyList(), 1), Peer("b", "거실 노트북", "macos", emptyList(), 1), Peer("c", "아이패드", "ipados", emptyList(), 1))
    private val photos = List(24) { Outgoing("제주도_$it.jpg", 6_170_000, true, "$it") { "".byteInputStream() } }
    private val files = List(7) { Received("content://x/$it", "사진$it.jpg", 1, "image/jpeg", "서재 PC", System.currentTimeMillis()) } +
        Received("content://x/d", "일정표.pdf", 1_200_000, "application/pdf", "서재 PC", System.currentTimeMillis()) +
        Received("content://x/e", "아주 길고 길어서 한 줄에 다 들어가지 않는 이름의 회의 자료 최종본.docx", 48_000_000, "application/msword", "거실 노트북", System.currentTimeMillis() - 86_400_000)
    private val base = State(name = "내 휴대폰", peers = peers, files = photos, tunnel = TunnelState("483920"), received = files, folder = "Download/PeerSend")
    private val moving = Transfer(true, "서재 PC", "windows", Phase.Moving, 24, 148_000_000, "7104", 15, "제주도_15.jpg", 91_800_000, 4_700_000, 12)
    private val request = Request("r", "거실 노트북", "macos", false, "7104", listOf(FileItem("회의록.docx", 1), FileItem("b", 1), FileItem("c", 1)), 64_000_000)

    private fun screen(state: State, tab: Int = 0, far: Boolean = false) = compose.setContent { PeerSend(state, actions, tab, far) }

    private fun shot(name: String) {
        val folder = System.getenv("PEERSEND_SHOTS") ?: return
        compose.waitForIdle()
        compose.runOnUiThread {
            val view = compose.activity.window.decorView
            val picture = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888).also { view.draw(Canvas(it)) }
            File(folder, "$name.png").outputStream().use { picture.compress(Bitmap.CompressFormat.PNG, 90, it) }
        }
    }

    private fun press(text: String) = compose.onNodeWithText(text).performClick()

    @Test
    fun sendsToTheChosenDevice() {
        screen(base)
        compose.onNodeWithText("받을 기기를 고르세요").assertIsNotEnabled()
        press("서재 PC")
        shot("send")
        press("서재 PC로 보내기")
        assertEquals(listOf("send a"), log)
    }

    @Test
    fun connectsWithACode() {
        screen(base, far = true)
        compose.onNodeWithText("연결").assertIsNotEnabled()
        compose.onNodeWithContentDescription("상대 코드 입력").performTextInput("21 7")
        shot("code")
        compose.onNodeWithContentDescription("상대 코드 입력").performTextInput("3049")
        compose.onNodeWithText("연결").assertIsEnabled()
        press("연결")
        assertEquals(listOf("code 217304"), log)
    }

    @Test
    fun asksBeforeReceiving() {
        screen(base.copy(request = request))
        shot("request")
        press("받기")
        press("거절")
        assertEquals(listOf("answer true", "answer false"), log)
    }

    @Test
    fun showsATransfer() {
        screen(base.copy(transfer = moving))
        shot("moving")
        press("중단")
        assertEquals(listOf("cancel"), log)
    }

    @Test
    fun waitingAndEmpty() {
        screen(State(name = "내 휴대폰", notice = Finished(false, "서재 PC", "lost", 2)))
        shot("empty")
    }

    @Test
    fun waiting() {
        screen(base.copy(transfer = moving.copy(phase = Phase.Waiting, done = 0)))
        shot("waiting")
    }

    @Test
    fun turnedOff() {
        screen(State(name = "내 휴대폰", remote = false), far = true)
        shot("off")
    }

    @Test
    fun deletesAfterAsking() {
        screen(base, 1)
        press("선택")
        compose.onNodeWithContentDescription("사진1.jpg").performClick()
        press("일정표.pdf")
        shot("select")
        press("삭제")
        assertEquals(emptyList<String>(), log)
        shot("delete")
    }

    @Test
    @Config(qualifiers = "ko-w390dp-h844dp-night-440dpi")
    fun receivedInTheDark() {
        screen(base, 1)
        shot("received-dark")
    }

    @Test
    fun nothingReceived() {
        screen(State(name = "내 휴대폰"), 1)
        shot("received-empty")
    }

    @Test
    fun changesSettings() {
        screen(base.copy(update = true), 2)
        shot("settings")
        compose.onNodeWithText("터널 서버").assertExists()
        compose.onAllNodes(androidx.compose.ui.test.hasText("바꾸기"))[2].performClick()
        press("직접 설치한 서버")
        compose.onNodeWithContentDescription("서버 주소").performTextInput("a b")
        press("저장")
        compose.onNodeWithText("서버 주소가 올바르지 않습니다").assertExists()
        shot("server")
        assertEquals(listOf("server a b null"), log)
    }

    @Test
    @Config(qualifiers = "en-w320dp-h568dp-320dpi", fontScale = 1.3f)
    fun smallPhoneWithLargeLetters() {
        screen(base.copy(notice = Finished(true, "서재 PC", "", 24)))
        shot("small")
    }

    @Test
    @Config(qualifiers = "en-w320dp-h568dp-320dpi", fontScale = 1.3f)
    fun smallPhoneMoving() {
        screen(base.copy(transfer = moving))
        shot("small-moving")
    }

    @Test
    @Config(qualifiers = "ko-w390dp-h844dp-night-440dpi")
    fun filesSheet() {
        screen(base)
        press("바꾸기")
        shot("files-dark")
    }
}
