package com.rhkr8521.p2ptransfer

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import androidx.annotation.RequiresApi
import com.rhkr8521.p2ptransfer.core.Peer
import com.rhkr8521.p2ptransfer.core.cleanLabel
import com.rhkr8521.p2ptransfer.core.knownSystem
import java.net.Inet4Address
import java.util.concurrent.Executors
import kotlin.random.Random

private const val SERVICE = "_peersend._tcp"

/** 같은 네트워크의 기기 찾기 (DNS-SD). 모든 일을 한 스레드에서 차례대로 한다. */
class Discovery(context: Context, private val name: () -> String, private val os: String, private val changed: (List<Peer>) -> Unit) {
    private val id = Random.nextBytes(8).joinToString("") { "%02x".format(it) }
    private val manager = context.getSystemService(NsdManager::class.java)
    private val multicast = context.getSystemService(WifiManager::class.java).createMulticastLock("peersend").apply { setReferenceCounted(false) }
    private val thread = Executors.newSingleThreadExecutor()
    private val peers = LinkedHashMap<String, Peer>()
    private val watching = HashMap<String, Any>()
    private val waiting = ArrayDeque<NsdServiceInfo>()
    private var resolving = false
    private var announced: NsdManager.RegistrationListener? = null
    private var browsing: NsdManager.DiscoveryListener? = null

    fun start(port: Int) = thread.execute {
        stopNow()
        runCatching { multicast.acquire() }
        announced = Announcement().also { listener ->
            val info = NsdServiceInfo().apply {
                serviceName = id
                serviceType = SERVICE
                this.port = port
                setAttribute("v", "2")
                setAttribute("id", id)
                setAttribute("n", name())
                setAttribute("os", os)
            }
            runCatching { manager.registerService(info, NsdManager.PROTOCOL_DNS_SD, listener) }
        }
        browsing = Browser().also { listener -> runCatching { manager.discoverServices(SERVICE, NsdManager.PROTOCOL_DNS_SD, listener) } }
    }

    fun stop() = thread.execute(::stopNow)

    /** 연결되지 않은 기기를 목록에서 뺀다. */
    fun forget(peer: String) = thread.execute { if (peers.remove(peer) != null) publish() }

    private fun stopNow() {
        announced?.let { runCatching { manager.unregisterService(it) } }
        browsing?.let { runCatching { manager.stopServiceDiscovery(it) } }
        announced = null
        browsing = null
        if (Build.VERSION.SDK_INT >= 34) watching.values.forEach(::unwatch)
        watching.clear()
        waiting.clear()
        peers.clear()
        runCatching { multicast.release() }
        publish()
    }

    private fun publish() = changed(peers.values.sortedWith(compareBy({ it.name.lowercase() }, { it.id })))

    private fun found(info: NsdServiceInfo) {
        val service = info.serviceName
        if (service == id || watching.size >= 100) return
        if (Build.VERSION.SDK_INT >= 34) {
            if (service !in watching) watch(info)
        } else if (waiting.none { it.serviceName == service }) {
            waiting.addLast(info)
            resolveNext()
        }
    }

    private fun lost(service: String) {
        if (Build.VERSION.SDK_INT >= 34) watching.remove(service)?.let(::unwatch)
        waiting.removeAll { it.serviceName == service }
        if (peers.remove(service) != null) publish()
    }

    private fun resolved(info: NsdServiceInfo) {
        fun text(key: String) = info.attributes[key]?.toString(Charsets.UTF_8).orEmpty()
        @Suppress("DEPRECATION")
        val addresses = (if (Build.VERSION.SDK_INT >= 34) info.hostAddresses else listOfNotNull(info.host)).sortedBy { it !is Inet4Address }.take(8)
        if (text("v") != "2" || info.port !in 1..65535 || addresses.isEmpty()) return
        peers[info.serviceName] = Peer(info.serviceName, cleanLabel(text("n")).ifEmpty { "?" }, knownSystem(text("os")), addresses, info.port)
        publish()
    }

    @RequiresApi(34)
    private fun watch(info: NsdServiceInfo) {
        val service = info.serviceName
        val callback = object : NsdManager.ServiceInfoCallback {
            override fun onServiceUpdated(info: NsdServiceInfo) {
                if (watching[service] === this) resolved(info)
            }

            override fun onServiceLost() {
                if (peers.remove(service) != null) publish()
            }

            override fun onServiceInfoCallbackRegistrationFailed(error: Int) {
                watching.remove(service)
            }

            override fun onServiceInfoCallbackUnregistered() = Unit
        }
        watching[service] = callback
        runCatching { manager.registerServiceInfoCallback(info, thread, callback) }
    }

    @RequiresApi(34)
    private fun unwatch(callback: Any) {
        runCatching { manager.unregisterServiceInfoCallback(callback as NsdManager.ServiceInfoCallback) }
    }

    /** Android 13까지는 한 번에 하나만 알아볼 수 있다. */
    @Suppress("DEPRECATION")
    private fun resolveNext() {
        if (resolving) return
        val info = waiting.removeFirstOrNull() ?: return
        resolving = true
        val done = { result: NsdServiceInfo? ->
            thread.execute {
                resolving = false
                if (browsing != null) result?.let(::resolved)
                resolveNext()
            }
        }
        try {
            manager.resolveService(info, object : NsdManager.ResolveListener {
                override fun onServiceResolved(info: NsdServiceInfo) = done(info)
                override fun onResolveFailed(info: NsdServiceInfo, error: Int) = done(null)
            })
        } catch (_: RuntimeException) {
            resolving = false
        }
    }

    private class Announcement : NsdManager.RegistrationListener {
        override fun onServiceRegistered(info: NsdServiceInfo) = Unit
        override fun onRegistrationFailed(info: NsdServiceInfo, error: Int) = Unit
        override fun onServiceUnregistered(info: NsdServiceInfo) = Unit
        override fun onUnregistrationFailed(info: NsdServiceInfo, error: Int) = Unit
    }

    private inner class Browser : NsdManager.DiscoveryListener {
        private fun run(work: () -> Unit) = thread.execute { if (browsing === this) work() }
        override fun onServiceFound(info: NsdServiceInfo) = run { found(info) }
        override fun onServiceLost(info: NsdServiceInfo) = run { lost(info.serviceName) }
        override fun onDiscoveryStarted(type: String) = Unit
        override fun onDiscoveryStopped(type: String) = Unit
        override fun onStartDiscoveryFailed(type: String, error: Int) = Unit
        override fun onStopDiscoveryFailed(type: String, error: Int) = Unit
    }
}
