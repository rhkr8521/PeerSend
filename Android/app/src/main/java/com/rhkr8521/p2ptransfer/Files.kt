package com.rhkr8521.p2ptransfer

import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Environment
import android.os.ParcelFileDescriptor
import android.provider.DocumentsContract
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.webkit.MimeTypeMap
import androidx.core.net.toUri
import androidx.documentfile.provider.DocumentFile
import com.rhkr8521.p2ptransfer.core.FileItem
import com.rhkr8521.p2ptransfer.core.Outgoing
import com.rhkr8521.p2ptransfer.core.Part
import com.rhkr8521.p2ptransfer.core.Store
import com.rhkr8521.p2ptransfer.core.cleanFilename
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.util.UUID

private val FOLDER = "${Environment.DIRECTORY_DOWNLOADS}/PeerSend"

data class Received(val uri: String, val name: String, val size: Long, val type: String, val sender: String, val time: Long) {
    val media get() = type.startsWith("image/") || type.startsWith("video/")
}

private fun typeOf(name: String) = MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substringAfterLast('.', "").lowercase()) ?: "application/octet-stream"

/** 사진.jpg, 사진 (1).jpg … 사진 (9).jpg. 모두 안 되면 겹치지 않게 시각을 붙인다. */
internal fun otherNames(name: String): Sequence<String> {
    val stem = name.substringBeforeLast('.', name).ifEmpty { name }
    return sequenceOf(name) + ((1L..9L).asSequence() + sequence { yield(System.currentTimeMillis()) }).map { "$stem ($it)${name.removePrefix(stem)}" }
}

/** 받은 파일을 저장하고, 무엇을 받았는지 기억한다. */
class Files(private val context: Context, private val preferences: Preferences, private val changed: () -> Unit) : Store {
    private val resolver = context.contentResolver
    private val list = File(context.filesDir, "received.json")

    val folderLabel: String
        get() = preferences.folder?.let { DocumentFile.fromTreeUri(context, it.toUri())?.name } ?: FOLDER

    override fun freeSpace(): Long {
        val onCard = preferences.folder?.let { !DocumentsContract.getTreeDocumentId(it.toUri()).startsWith("primary:") } ?: false
        return if (onCard) Long.MAX_VALUE else Environment.getExternalStorageDirectory().usableSpace // 다른 저장소의 남은 공간은 알 수 없다
    }

    override fun create(file: FileItem): Part {
        val folder = preferences.folder
        val type = typeOf(file.name)
        val uri = if (folder != null) {
            DocumentFile.fromTreeUri(context, folder.toUri())?.createFile(type, file.name)?.uri
        } else {
            // Android 10은 다른 앱이 지운 파일을 목록에 남겨 두기도 한다. 그러면 같은 이름으로 만들 수 없다
            otherNames(file.name).firstNotNullOfOrNull { insert(it, type) }
        } ?: throw IOException("cannot create ${file.name}")
        return Saving(uri, file, type, folder == null)
    }

    private fun insert(name: String, type: String): Uri? = runCatching {
        resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, name)
            put(MediaStore.MediaColumns.MIME_TYPE, type)
            put(MediaStore.MediaColumns.RELATIVE_PATH, FOLDER)
            put(MediaStore.MediaColumns.IS_PENDING, 1) // 다 받기 전에는 다른 앱에 보이지 않는다
        })
    }.getOrNull()

    private inner class Saving(private val uri: Uri, private val file: FileItem, private val type: String, private val shared: Boolean) : Part {
        private val output = try {
            ParcelFileDescriptor.AutoCloseOutputStream(resolver.openFileDescriptor(uri, "w") ?: throw IOException("cannot open"))
        } catch (error: Exception) {
            delete(uri)
            throw error
        }

        override fun write(data: ByteArray) = output.write(data)

        override fun finish(sender: String) {
            output.close()
            if (shared) resolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
            remember(Received(uri.toString(), nameOf(uri) ?: file.name, file.size, type, sender, System.currentTimeMillis()))
        }

        override fun discard() {
            runCatching { output.close() }
            delete(uri)
        }
    }

    private fun nameOf(uri: Uri): String? = runCatching {
        resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null }
    }.getOrNull()

    private fun delete(uri: Uri): Boolean = runCatching {
        if (DocumentsContract.isDocumentUri(context, uri)) DocumentsContract.deleteDocument(resolver, uri) else resolver.delete(uri, null, null) > 0
    }.getOrDefault(false)

    // ===== 받은 파일 목록 =====

    @Synchronized
    fun received(): List<Received> {
        val saved = runCatching { JSONArray(list.readText()) }.getOrNull() ?: return olderFiles().also(::save)
        return List(saved.length()) { at ->
            saved.getJSONObject(at).run { Received(getString("uri"), getString("name"), getLong("size"), getString("type"), getString("sender"), getLong("time")) }
        }
    }

    private fun save(files: List<Received>) {
        val body = JSONArray(files.map { JSONObject().put("uri", it.uri).put("name", it.name).put("size", it.size).put("type", it.type).put("sender", it.sender).put("time", it.time) })
        val fresh = File(list.path + ".new").apply { writeText(body.toString()) }
        fresh.renameTo(list)
    }

    @Synchronized
    private fun remember(file: Received) {
        save((listOf(file) + received()).take(5000))
        changed()
    }

    /** 다른 앱에서 지운 파일을 목록에서 뺀다. */
    @Synchronized
    fun forgetMissing() {
        val files = received()
        val left = files.filter { nameOf(it.uri.toUri()) != null }
        if (left.size != files.size) save(left)
    }

    @Synchronized
    fun delete(files: Collection<Received>) {
        val gone = files.filter { delete(it.uri.toUri()) || nameOf(it.uri.toUri()) == null }.toSet()
        save(received() - gone)
    }

    /** 1.x에서 받은 파일. 이 앱이 만든 것만 보인다. */
    private fun olderFiles(): List<Received> = runCatching {
        val columns = arrayOf(MediaStore.MediaColumns._ID, MediaStore.MediaColumns.DISPLAY_NAME, MediaStore.MediaColumns.SIZE, MediaStore.MediaColumns.MIME_TYPE, MediaStore.MediaColumns.DATE_ADDED)
        val order = "${MediaStore.MediaColumns.DATE_ADDED} DESC"
        resolver.query(MediaStore.Downloads.EXTERNAL_CONTENT_URI, columns, "${MediaStore.MediaColumns.OWNER_PACKAGE_NAME}=?", arrayOf(context.packageName), order)?.use { rows ->
            generateSequence { if (rows.moveToNext()) rows else null }.take(1000).map {
                val name = it.getString(1) ?: "file"
                Received(ContentUris.withAppendedId(MediaStore.Downloads.EXTERNAL_CONTENT_URI, it.getLong(0)).toString(), name, it.getLong(2), it.getString(3) ?: typeOf(name), "", it.getLong(4) * 1000)
            }.toList()
        }
    }.getOrNull() ?: emptyList()

    // ===== 보낼 파일 =====

    private val copies = File(context.cacheDir, "outgoing")

    /** 고른 파일의 이름과 크기를 읽는다. 읽을 수 없으면 null */
    fun outgoing(uri: Uri): Outgoing? = runCatching {
        if (uri.scheme != "content") return null // 다른 앱이 이 앱의 내부 파일을 보내게 하지 못한다
        var name = "file"
        var size = -1L
        resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use {
            if (it.moveToFirst()) {
                name = it.getString(0) ?: name
                if (!it.isNull(1)) size = it.getLong(1)
            }
        }
        val type = resolver.getType(uri).orEmpty()
        val media = type.startsWith("image/") || type.startsWith("video/")
        // 크기가 틀리게 적혀 있는 앱이 있어 실제 길이를 먼저 믿는다
        val real = resolver.openAssetFileDescriptor(uri, "r")?.use { it.length } ?: return null
        if (real >= 0) size = real
        if (size < 0) { // 크기를 알 수 없는 파일은 복사해서 잰다
            copies.mkdirs()
            val copy = File(copies, UUID.randomUUID().toString())
            resolver.openInputStream(uri)?.use { input -> copy.outputStream().use(input::copyTo) } ?: return null
            return Outgoing(cleanFilename(name), copy.length(), media, uri.toString()) { copy.inputStream() }
        }
        Outgoing(cleanFilename(name), size, media, uri.toString()) { resolver.openInputStream(uri) ?: throw IOException("cannot open") }
    }.getOrNull()

    fun clearCopies() {
        copies.deleteRecursively()
    }
}
