"""같은 네트워크의 기기 찾기 (DNS-SD)"""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import logging
import re
import secrets
import socket
from typing import Any, Callable

import psutil
from zeroconf import IPVersion, ServiceStateChange, Zeroconf
from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

from .protocol import SYSTEMS, clean_label

SERVICE = "_peersend._tcp.local."
MAX_PEERS = 100
log = logging.getLogger("peersend")


def local_addresses() -> list[str]:
    """이 PC의 IPv4 주소. 인터넷으로 나가는 주소가 맨 앞에 온다."""
    first = ""
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))  # 실제로 보내는 것은 없다
        first = probe.getsockname()[0]
    found = []
    stats = psutil.net_if_stats()
    for name, entries in psutil.net_if_addrs().items():
        if name in stats and not stats[name].isup:
            continue
        for entry in entries:
            if entry.family == socket.AF_INET and not ipaddress.ip_address(entry.address).is_loopback:
                found.append(entry.address)
    return sorted(set(found), key=lambda ip: (ip != first, ipaddress.ip_address(ip).is_link_local, ip))


class Discovery:
    def __init__(self, name: Callable[[], str], system: str, port: int, changed: Callable[[], None]) -> None:
        self.id = secrets.token_hex(8)
        self.peers: dict[str, dict[str, Any]] = {}
        self.addresses: list[str] = []
        self._name, self._system, self._port, self._changed = name, system, port, changed
        self._zeroconf: AsyncZeroconf | None = None
        self._browser: AsyncServiceBrowser | None = None
        self._task: asyncio.Task[None] | None = None
        self._lookups: set[asyncio.Task[None]] = set()
        self._restart = asyncio.Event()

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    def refresh(self) -> None:
        self._restart.set()

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        await self._close()

    async def _run(self) -> None:
        while True:
            addresses = await asyncio.to_thread(local_addresses)
            if addresses != self.addresses or self._restart.is_set() or (addresses and not self._zeroconf):
                # Wi-Fi가 바뀌면 새 주소로 다시 알린다
                self._restart.clear()
                self.addresses = addresses
                await self._close()
                self.peers.clear()
                self._changed()
                if addresses:
                    try:
                        await self._open(addresses)
                    except Exception as error:  # 다음 차례에 다시 해 본다
                        log.warning("discovery failed: %r", error)
                        await self._close()
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._restart.wait(), 5)

    async def _open(self, addresses: list[str]) -> None:
        self._zeroconf = AsyncZeroconf(interfaces=addresses, ip_version=IPVersion.V4Only)
        info = AsyncServiceInfo(
            SERVICE, f"{self.id}.{SERVICE}", addresses=[socket.inet_aton(ip) for ip in addresses], port=self._port,
            properties={"v": "2", "id": self.id, "n": self._name(), "os": self._system}, server=f"peersend-{self.id}.local.",
            host_ttl=120, other_ttl=120)
        await self._zeroconf.async_register_service(info, cooperating_responders=True)
        self._browser = AsyncServiceBrowser(self._zeroconf.zeroconf, SERVICE, handlers=[self._on_change])

    async def _close(self) -> None:
        for task in self._lookups:
            task.cancel()
        browser, zeroconf, self._browser, self._zeroconf = self._browser, self._zeroconf, None, None
        with contextlib.suppress(Exception):
            if browser:
                await browser.async_cancel()
        with contextlib.suppress(Exception):
            if zeroconf:
                await asyncio.wait_for(zeroconf.async_unregister_all_services(), 3)
        with contextlib.suppress(Exception):
            if zeroconf:
                await zeroconf.async_close()

    def _on_change(self, zeroconf: Zeroconf, service_type: str, name: str, state_change: ServiceStateChange) -> None:
        peer = name.removesuffix("." + SERVICE)
        if peer == self.id or not re.fullmatch(r"[0-9a-f]{16}", peer):
            return
        if state_change is ServiceStateChange.Removed:
            self.forget(peer)
        elif len(self._lookups) < MAX_PEERS:
            task = asyncio.create_task(self._lookup(zeroconf, peer, name))
            self._lookups.add(task)
            task.add_done_callback(self._lookups.discard)

    async def _lookup(self, zeroconf: Zeroconf, peer: str, name: str) -> None:
        info = AsyncServiceInfo(SERVICE, name)
        if not await info.async_request(zeroconf, 3000) or not info.port:
            return
        text = {key: value or "" for key, value in info.decoded_properties.items()}
        addresses = [ip for ip in info.parsed_addresses(IPVersion.V4Only) if not ipaddress.ip_address(ip).is_loopback][:8]
        if text.get("v") != "2" or not addresses or (peer not in self.peers and len(self.peers) >= MAX_PEERS):
            return
        system = text.get("os", "")
        self.peers[peer] = {"name": clean_label(text.get("n")) or addresses[0], "os": system if system in SYSTEMS else "", "addresses": addresses, "port": info.port}
        self._changed()

    def forget(self, peer: str) -> None:
        if self.peers.pop(peer, None):
            self._changed()


async def connect(addresses: list[str], port: int, limit: float = 5) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """주소가 여럿이면 동시에 걸어 먼저 되는 것을 쓴다."""
    tasks = [asyncio.create_task(asyncio.open_connection(ip, port, limit=1 << 20)) for ip in addresses]
    winner = None
    try:
        async with asyncio.timeout(limit):
            for done in asyncio.as_completed(tasks):
                with contextlib.suppress(OSError):
                    winner = await done
                    return winner
    except TimeoutError:
        pass
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
            elif not task.cancelled() and not task.exception() and task.result() is not winner:
                task.result()[1].close()
    raise ConnectionError("no address answered")
