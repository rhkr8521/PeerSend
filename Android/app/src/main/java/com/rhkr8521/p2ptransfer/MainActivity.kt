package com.rhkr8521.p2ptransfer

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.core.content.IntentCompat
import androidx.core.net.toUri
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.google.android.play.core.appupdate.AppUpdateManagerFactory
import com.google.android.play.core.install.model.UpdateAvailability
import com.rhkr8521.p2ptransfer.core.Peer
import com.rhkr8521.p2ptransfer.ui.PeerSend

class MainActivity : ComponentActivity(), Actions {
    private val model by lazy { (application as App).model }
    private val photos = registerForActivityResult(ActivityResultContracts.PickMultipleVisualMedia()) { model.add(it) }
    private val documents = registerForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { model.add(it) }
    private val folder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
        if (uri != null) {
            contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
            model.setFolder(uri.toString())
        }
    }
    private val permission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { model.checkNotifications() }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) shared(intent)
        setContent {
            val state by model.state.collectAsStateWithLifecycle()
            LaunchedEffect(state.transfer != null) {
                if (state.transfer != null) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
            PeerSend(state, this)
        }
        if (Build.VERSION.SDK_INT >= 33 && model.shouldAskForNotifications()) permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        runCatching {
            AppUpdateManagerFactory.create(this).appUpdateInfo.addOnSuccessListener { if (it.updateAvailability() == UpdateAvailability.UPDATE_AVAILABLE) model.setUpdate() }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        shared(intent)
    }

    /** 다른 앱에서 공유한 파일 */
    private fun shared(intent: Intent) {
        model.add(when (intent.action) {
            Intent.ACTION_SEND -> listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
            Intent.ACTION_SEND_MULTIPLE -> IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty().filterNotNull()
            else -> return
        })
    }

    private fun launch(intent: Intent) = try {
        startActivity(intent)
    } catch (_: ActivityNotFoundException) {
        Toast.makeText(this, Texts.current().cannotOpen, Toast.LENGTH_SHORT).show()
    }

    override fun pick(photos: Boolean) =
        if (photos) this.photos.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageAndVideo)) else documents.launch(arrayOf("*/*"))

    override fun removeFile(id: String) = model.removeFile(id)
    override fun clearFiles() = model.clearFiles()
    override fun search() = model.search()
    override fun send(peer: Peer) = model.send(peer)
    override fun send(code: String) = model.send(code)
    override fun answer(accept: Boolean) = model.answer(accept)
    override fun cancel() = model.cancel()
    override fun closeNotice() = model.closeNotice()

    override fun open(file: Received) = launch(Intent(Intent.ACTION_VIEW).setDataAndType(file.uri.toUri(), file.type).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))

    override fun share(files: Collection<Received>) {
        val uris = ArrayList(files.map { it.uri.toUri() })
        val type = files.map { it.type }.distinct().singleOrNull() ?: "*/*"
        launch(Intent.createChooser(Intent(Intent.ACTION_SEND_MULTIPLE).setType(type).putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION), null))
    }

    override fun delete(files: Collection<Received>) = model.delete(files)
    override fun refreshReceived() = model.refreshReceived()
    override fun rename(name: String) = model.rename(name)
    override fun pickFolder() = folder.launch(null)
    override fun turnOnNotifications() = launch(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
    override fun setRemote(on: Boolean) = model.setRemote(on)
    override fun setServer(address: String, key: String?) = model.setServer(address, key)
    override fun openLink(address: String) = launch(Intent(Intent.ACTION_VIEW, address.toUri()))
    override fun update() = openLink("https://play.google.com/store/apps/details?id=$packageName")
}
