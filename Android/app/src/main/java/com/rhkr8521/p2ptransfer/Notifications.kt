package com.rhkr8521.p2ptransfer

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.wifi.WifiManager
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.rhkr8521.p2ptransfer.core.Finished
import com.rhkr8521.p2ptransfer.core.Phase
import com.rhkr8521.p2ptransfer.core.Request
import com.rhkr8521.p2ptransfer.core.Transfer
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.takeWhile
import kotlinx.coroutines.launch

private const val REQUESTS = "requests"
private const val TRANSFERS = "transfers"
private const val REQUEST = 1
private const val TRANSFER = 2
private const val RESULT = 3

class Notifications(private val context: Context) {
    private val manager = NotificationManagerCompat.from(context)
    private val t get() = Texts.current()

    init {
        manager.createNotificationChannel(NotificationChannel(REQUESTS, t.channelRequests, NotificationManager.IMPORTANCE_HIGH))
        manager.createNotificationChannel(NotificationChannel(TRANSFERS, t.channelTransfers, NotificationManager.IMPORTANCE_LOW))
        for (old in listOf("p2p_incoming_request", "p2p_transfer_progress")) manager.deleteNotificationChannel(old)
    }

    val allowed get() = manager.areNotificationsEnabled()

    private fun builder(channel: String) = NotificationCompat.Builder(context, channel).setSmallIcon(R.drawable.ic_notification).setColor(0xFF17508F.toInt())
        .setContentIntent(PendingIntent.getActivity(context, 0, Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE))

    @SuppressLint("MissingPermission")
    private fun show(id: Int, notification: Notification) {
        if (allowed && (android.os.Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == 0)) manager.notify(id, notification)
    }

    fun ask(request: Request) = show(REQUEST, builder(REQUESTS).setContentTitle(t.incoming(request.name)).setPriority(NotificationCompat.PRIORITY_HIGH).setAutoCancel(true)
        .setContentText("${t.andMore(request.files[0].name, request.files.size)} · ${t.size(request.total)}").build())

    fun finished(result: Finished) {
        val title = when {
            result.error.isNotEmpty() -> t.error(result.error)
            result.sending -> t.sent(result.peer, result.count)
            else -> t.receivedFrom(result.peer, result.count)
        }
        show(RESULT, builder(REQUESTS).setContentTitle(title).setAutoCancel(true).build())
    }

    fun clearRequest() = manager.cancel(REQUEST)
    fun clear() = manager.cancelAll()

    fun progress(transfer: Transfer?): Notification {
        val percent = transfer?.let { if (it.total > 0) (it.done * 100 / it.total).toInt() else 0 } ?: 0
        return builder(TRANSFERS).setOngoing(true).setOnlyAlertOnce(true).setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setContentTitle(transfer?.let { if (it.sending) t.sendingTo(it.peer) else t.receivingFrom(it.peer) } ?: t.connecting)
            .setContentText(transfer?.remaining?.let { "$percent% · ${t.left(t.duration(it))}" } ?: "$percent%")
            .setProgress(100, percent, transfer == null || transfer.phase != Phase.Moving)
            .addAction(0, t.stop, PendingIntent.getService(context, 0, Intent(context, TransferService::class.java).setAction("stop"), PendingIntent.FLAG_IMMUTABLE))
            .build()
    }

    fun update(transfer: Transfer) = show(TRANSFER, progress(transfer))
}

/** 전송하는 동안 화면을 꺼도 멈추지 않게 한다. */
class TransferService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val model get() = (application as App).model
    private lateinit var awake: PowerManager.WakeLock
    private lateinit var wifi: WifiManager.WifiLock

    override fun onCreate() {
        val notifications = Notifications(this)
        awake = getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "peersend:transfer").apply { acquire(6 * 60 * 60 * 1000L) }
        @Suppress("DEPRECATION")
        wifi = applicationContext.getSystemService(WifiManager::class.java).createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "peersend:transfer").apply { acquire() }
        try {
            ServiceCompat.startForeground(this, TRANSFER, notifications.progress(model.state.value.transfer), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        } catch (_: IllegalStateException) { // 화면이 없을 때는 시작할 수 없다. 전송은 그대로 한다
            return stopSelf()
        }
        scope.launch {
            model.state.takeWhile { it.transfer != null }.collect { state ->
                state.transfer?.let(notifications::update)
                delay(500)
            }
            stopSelf()
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == "stop") model.cancel()
        return START_NOT_STICKY
    }

    /** Android 15부터 이 종류의 서비스는 하루 6시간까지만 쓸 수 있다. */
    override fun onTimeout(startId: Int, type: Int) {
        model.cancel()
        stopSelf()
    }

    override fun onDestroy() {
        scope.cancel()
        if (awake.isHeld) awake.release()
        if (wifi.isHeld) wifi.release()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        fun start(context: Context) {
            runCatching { ContextCompat.startForegroundService(context, Intent(context, TransferService::class.java)) }
        }
    }
}
