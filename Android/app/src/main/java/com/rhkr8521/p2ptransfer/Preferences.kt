package com.rhkr8521.p2ptransfer

import android.content.Context
import android.os.Build
import android.provider.Settings
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.edit
import com.rhkr8521.p2ptransfer.core.PUBLIC_SERVER
import com.rhkr8521.p2ptransfer.core.cleanLabel
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class Preferences(private val context: Context) {
    private val values = context.getSharedPreferences("peersend", Context.MODE_PRIVATE)

    init {
        if (!values.contains("ready")) {
            // 1.x에서 고른 저장 폴더만 이어 쓰고, Tunneler 주소와 토큰은 지운다
            val folder = context.getSharedPreferences("p2p_storage", Context.MODE_PRIVATE).getString("save_tree_uri", null)
            values.edit { putBoolean("ready", true).putString("folder", folder) }
            for (name in listOf("p2p_storage", "p2p_android_prefs", "p2p_android_secure_prefs")) context.deleteSharedPreferences(name)
        }
    }

    var name: String
        get() = values.getString("name", null) ?: defaultName()
        set(value) = values.edit { putString("name", cleanLabel(value).ifEmpty { null }) }

    private fun defaultName() = cleanLabel(Settings.Global.getString(context.contentResolver, Settings.Global.DEVICE_NAME) ?: "").ifEmpty { cleanLabel(Build.MODEL) }.ifEmpty { "Android" }

    /** 고른 폴더. 없으면 다운로드/PeerSend */
    var folder: String?
        get() = values.getString("folder", null)?.takeIf { uri -> context.contentResolver.persistedUriPermissions.any { it.uri.toString() == uri && it.isWritePermission } }
        set(value) = values.edit { putString("folder", value) }

    var remote: Boolean
        get() = values.getBoolean("remote", true)
        set(value) = values.edit { putBoolean("remote", value) }

    /** 비어 있으면 공개 서버 */
    var ownServer: String
        get() = values.getString("server", "").orEmpty()
        set(value) = values.edit { putString("server", value) }

    val server get() = ownServer.ifEmpty { PUBLIC_SERVER }

    var askedForNotifications: Boolean
        get() = values.getBoolean("asked", false)
        set(value) = values.edit { putBoolean("asked", value) }

    /** 접속 키. 이 기기의 보안 칩에 있는 키로 암호화해 둔다. */
    var key: String
        get() = runCatching {
            if (ownServer.isEmpty()) return ""
            val saved = Base64.decode(values.getString("key", null) ?: return "", Base64.NO_WRAP)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, secret(), GCMParameterSpec(128, saved, 0, 12)) }
            String(cipher.doFinal(saved, 12, saved.size - 12))
        }.getOrDefault("")
        set(value) {
            val sealed = if (value.isEmpty()) null else runCatching {
                val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, secret()) }
                Base64.encodeToString(cipher.iv + cipher.doFinal(value.toByteArray()), Base64.NO_WRAP)
            }.getOrNull()
            values.edit { putString("key", sealed) }
        }

    private fun secret(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey("peersend", null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
            init(KeyGenParameterSpec.Builder("peersend", KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build())
            generateKey()
        }
    }
}
