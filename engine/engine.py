"""PeerSend 엔진. 화면은 state()를 보여 주고 아래 메서드를 부른다. 모두 한 이벤트 루프에서 돈다."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import secrets
import shutil
import tempfile
import time
from collections import Counter, deque
from pathlib import Path
from typing import Any, AsyncIterator, Awaitable, Callable, Optional

from . import discovery, tunnel
from .protocol import (CHUNK, DATA, JSON, MAX_FILES, ProtocolError, SecureChannel, Stream, TcpStream, clean_filename, clean_label, decline_reason, known_system,
                       parse_json, parse_offer, start_receiver, start_sender)
from .settings import PUBLIC_SERVER, Settings, clean_server, detect_language, system_name
from .storage import Part, remove_leftovers
from .version import ENGINE_VERSION

PORT = 37021
HELLO_TIMEOUT = 15
CANCEL_TIMEOUT = 2
ANSWER_TIMEOUT = 120
STALL_TIMEOUT = 90
MAX_STRANGERS, MAX_STRANGERS_PER_ADDRESS = 16, 4  # 아직 무엇을 보낼지 말하지 않은 연결
SPARE_DISK = 200 * 1024 * 1024
log = logging.getLogger("peersend")


class Failure(Exception):
    """사용자에게 보여 줄 이유. 문장은 화면이 정한다."""


async def _steady(work: Callable[..., Any], *args: Any) -> Any:
    """취소되어도 이미 시작한 디스크 작업이 끝난 다음에 멈춘다."""
    job = asyncio.ensure_future(asyncio.to_thread(work, *args))
    try:
        return await asyncio.shield(job)
    except asyncio.CancelledError:
        await asyncio.wait({job})
        raise


def _ignore_result(task: asyncio.Task[Any]) -> None:
    if not task.cancelled():
        task.exception()


class Watcher:
    """화면 하나에 보낼 소식. 상태가 여러 번 바뀌어도 한 번만 보내고, 순서는 소식이 먼저다."""

    def __init__(self) -> None:
        self._events: deque[dict[str, Any]] = deque(maxlen=50)
        self._dirty, self._wake = True, asyncio.Event()
        self._wake.set()

    def put(self, event: dict[str, Any]) -> None:
        if event["type"] == "changed":
            self._dirty = True
        else:
            self._events.append(event)
        self._wake.set()

    async def get(self) -> dict[str, Any]:
        while True:
            if self._events:
                return self._events.popleft()
            if self._dirty:
                self._dirty = False
                return {"type": "changed"}
            self._wake.clear()
            await self._wake.wait()


class Engine:
    def __init__(self, settings: Optional[Settings] = None, port: int = PORT) -> None:
        self.settings = settings or Settings().load()
        self.language = detect_language()
        self.listening = port
        self.latest = ""  # 새 버전이 나왔으면 그 번호
        self.request: Optional[dict[str, Any]] = None
        self.transfer: Optional[dict[str, Any]] = None
        self.files: list[dict[str, Any]] = []
        self.discovery: Optional[discovery.Discovery] = None
        self.tunnel: Optional[tunnel.Listener] = None
        self._server: Optional[asyncio.Server] = None
        self._answer: Optional[asyncio.Future[bool]] = None
        self._job: Optional[asyncio.Task[Any]] = None
        self._strangers: Counter[str] = Counter()
        self._tasks: set[asyncio.Task[Any]] = set()
        self._uploads: Optional[str] = None
        self._watchers: set[Watcher] = set()

    # ===== 켜고 끄기 =====
    async def start(self) -> None:
        remove_leftovers(Path(self.settings.save_path))
        for port in (self.listening, 0):
            try:
                self._server = await asyncio.start_server(self._on_connection, "0.0.0.0", port, limit=1 << 20)
                break
            except OSError as error:
                log.warning("port %s: %s", port, error)
        if self._server:
            self.listening = self._server.sockets[0].getsockname()[1]
            self.discovery = discovery.Discovery(lambda: self.settings.name, system_name(), self.listening, self.changed)
            self.discovery.start()
        await self._restart_tunnel()

    async def stop(self) -> None:
        for task in [self._job, *self._tasks]:
            if task and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await asyncio.wait_for(task, 3)
        if self._server:
            self._server.close()
        if self.tunnel:
            await self.tunnel.stop()
        if self.discovery:
            await self.discovery.stop()
        self.clear_files()

    async def _restart_tunnel(self) -> None:
        old, self.tunnel = self.tunnel, None
        if old:
            await old.stop()
        if self.settings.remote:
            self.tunnel = tunnel.Listener(self.server, self.settings.key, self._on_remote, self.changed)
            self.tunnel.start()
        self.changed()

    @property
    def server(self) -> str:
        return self.settings.server or PUBLIC_SERVER

    # ===== 화면 =====
    def state(self) -> dict[str, Any]:
        peers = sorted(self.discovery.peers.items(), key=lambda item: (item[1]["name"].lower(), item[0])) if self.discovery else []
        return {
            "version": ENGINE_VERSION, "latest": self.latest, "language": self.language, "name": self.settings.name, "os": system_name(),
            "address": next(iter(self.discovery.addresses), "") if self.discovery else "", "savePath": self.settings.save_path,
            "peers": [{"id": key, "name": peer["name"], "os": peer["os"], "address": peer["addresses"][0]} for key, peer in peers],
            "remote": {
                "on": self.settings.remote, "public": not self.settings.server, "server": self.server, "hasKey": bool(self.settings.key),
                "status": self.tunnel.status if self.tunnel else "off", "error": self.tunnel.error if self.tunnel else "", "code": self.tunnel.code if self.tunnel else None,
            },
            "files": [{"id": file["id"], "name": file["name"], "size": file["size"]} for file in self.files],
            "request": self.request, "transfer": self.transfer,
        }

    def changed(self) -> None:
        self._publish({"type": "changed"})

    def _publish(self, event: dict[str, Any]) -> None:
        for watcher in self._watchers:
            watcher.put(event)

    @contextlib.asynccontextmanager
    async def watch(self) -> AsyncIterator[Watcher]:
        watcher = Watcher()
        self._watchers.add(watcher)
        try:
            yield watcher
        finally:
            self._watchers.discard(watcher)

    @property
    def busy(self) -> bool:
        return bool(self.request or self._job)

    # ===== 설정 =====
    def set_name(self, name: str) -> None:
        self.settings.name = clean_label(name) or self.settings.name
        self.settings.save()
        if self.discovery:
            self.discovery.refresh()
        self.changed()

    def set_save_path(self, path: str) -> None:
        if not os.path.isdir(path):
            raise Failure("folder")
        self.settings.save_path = path
        self.settings.save()
        self.changed()

    async def set_remote(self, on: bool, server: str, key: Optional[str]) -> None:
        try:
            server = clean_server(server) if server.strip() else ""
        except ValueError as error:
            raise Failure("server") from error
        if server == PUBLIC_SERVER:
            server = ""
        if server != self.settings.server and key is None:
            key = ""  # 한 서버의 키를 다른 서버에 보내지 않는다
        self.settings.remote, self.settings.server = on, server
        if not server:
            key = ""
        if key is not None:
            await asyncio.to_thread(self.settings.save_key, key.strip()[:200])
        self.settings.save()
        await self._restart_tunnel()

    def set_latest(self, version: str) -> None:
        if version != self.latest:
            self.latest = version
            self.changed()

    def refresh(self) -> None:
        if self.discovery:
            self.discovery.refresh()

    # ===== 보낼 파일 =====
    def add_paths(self, paths: list[str]) -> None:
        for path in paths:
            if os.path.isfile(path):
                self._add(os.path.basename(path), path, False)
        self.changed()

    def _add(self, name: str, path: str, temporary: bool) -> None:
        if len(self.files) >= MAX_FILES:
            raise Failure("files")
        self.files.append({"id": secrets.token_hex(8), "name": clean_filename(name), "size": os.path.getsize(path), "path": path, "temporary": temporary})

    async def add_upload(self, name: str, chunks: AsyncIterator[bytes]) -> None:
        """화면에 끌어다 놓은 파일"""
        if len(self.files) >= MAX_FILES:
            raise Failure("files")
        if not self._uploads:
            self._uploads = tempfile.mkdtemp(prefix="peersend-")
        handle, path = tempfile.mkstemp(dir=self._uploads)
        try:
            with os.fdopen(handle, "wb") as file:
                async for chunk in chunks:
                    await asyncio.to_thread(file.write, chunk)
            self._add(name, path, True)
        except BaseException as error:
            with contextlib.suppress(OSError):
                os.unlink(path)
            if isinstance(error, OSError):
                raise Failure("disk") from error
            raise
        self.changed()

    def remove_file(self, identifier: str) -> None:
        for file in [file for file in self.files if file["id"] == identifier]:
            self._forget(file)
        self.changed()

    def _forget(self, file: dict[str, Any]) -> None:
        with contextlib.suppress(ValueError):
            self.files.remove(file)
        if file["temporary"]:
            with contextlib.suppress(OSError):
                os.unlink(file["path"])

    def clear_files(self) -> None:
        for file in list(self.files):
            self._forget(file)
        if self._uploads:
            shutil.rmtree(self._uploads, ignore_errors=True)
            self._uploads = None
        self.changed()

    # ===== 전송 =====
    def answer(self, identifier: str, accept: bool) -> None:
        if not self.request or self.request["id"] != identifier or not self._answer or self._answer.done():
            raise Failure("gone")
        self._answer.set_result(accept)

    def cancel(self) -> None:
        if self._job:
            self._job.cancel()

    def _finished(self, direction: str, peer: str, error: str = "", count: int = 0) -> None:
        self.transfer = None
        self._publish({"type": "finished", "direction": direction, "peer": peer, "error": error, "count": count})
        self.changed()

    def _begin(self, direction: str, peer: str, system: str, phase: str, files: int, total: int) -> dict[str, Any]:
        self.transfer = {"id": secrets.token_hex(8), "direction": direction, "peer": peer, "os": system, "pin": "", "phase": phase,
                         "count": files, "index": 0, "file": "", "done": 0, "total": total, "speed": 0, "remaining": None}
        self.changed()
        return self.transfer

    def _meter(self, state: dict[str, Any]) -> Callable[[int], None]:
        marks: list[tuple[float, int]] = [(time.monotonic(), 0)]

        def add(size: int) -> None:
            state["done"] += size
            now = time.monotonic()
            if now - marks[-1][0] < 0.2 and state["done"] < state["total"]:
                return
            marks.append((now, state["done"]))
            while len(marks) > 2 and now - marks[0][0] > 4:  # 최근 4초의 속도
                marks.pop(0)
            elapsed = now - marks[0][0]
            state["speed"] = int((state["done"] - marks[0][1]) / elapsed) if elapsed else 0
            state["remaining"] = round((state["total"] - state["done"]) / state["speed"]) if state["speed"] else None
            self.changed()
        return add

    # ----- 보내기 -----
    def send(self, peer: str = "", code: str = "") -> None:
        if self.busy:
            raise Failure("busy")
        if not self.files:
            raise Failure("files")
        files = list(self.files)
        if code:
            code = re.sub(r"[\s-]", "", code)
            if not re.fullmatch(r"\d{6}", code):
                raise Failure("not_found")
            if self.tunnel and self.tunnel.code == code:
                raise Failure("own_code")
            name, system, connect = f"{code[:3]} {code[3:]}", "", self._connect_remote(code)
        else:
            target = self.discovery.peers.get(peer) if self.discovery else None
            if not target:
                raise Failure("gone")
            name, system, connect = target["name"], target["os"], self._connect_near(peer, target)
        state = self._begin("send", name, system, "connecting", len(files), sum(file["size"] for file in files))
        self._job = asyncio.create_task(self._send(state, connect, files))

    async def _connect_near(self, peer: str, target: dict[str, Any]) -> Stream:
        try:
            return TcpStream(*await discovery.connect(target["addresses"], target["port"]))
        except ConnectionError as error:
            if self.discovery:
                self.discovery.forget(peer)  # 꺼진 기기다
            raise Failure("connect") from error

    async def _connect_remote(self, code: str) -> Stream:
        try:
            return await tunnel.connect(self.server, self.settings.key, code)
        except tunnel.TunnelError as error:
            reason = str(error)
            raise Failure(reason if reason in ("not_found", "busy", "too_many", "denied", "full") else "connect") from error

    async def _send(self, state: dict[str, Any], connect: Awaitable[Stream], files: list[dict[str, Any]]) -> None:
        stream: Optional[Stream] = None
        channel: Optional[SecureChannel] = None
        reply: Optional[asyncio.Task[dict[str, Any]]] = None
        error = ""
        try:
            stream = await connect
            async with asyncio.timeout(HELLO_TIMEOUT):
                channel = await start_sender(stream)
                offer = []
                for file in files:
                    offer.append({"name": file["name"], "size": await asyncio.to_thread(os.path.getsize, file["path"])})
                await channel.send_json({"t": "offer", "name": self.settings.name, "os": system_name(), "files": offer})
            state.update(pin=channel.pin, phase="waiting", total=sum(item["size"] for item in offer))
            self.changed()
            async with asyncio.timeout(ANSWER_TIMEOUT + 15):
                first = await channel.receive_json()
            if first.get("t") != "accept":
                raise Failure(decline_reason(first) if first.get("t") == "decline" else "cancelled_by_peer")
            # 코드로 연결하면 상대가 수락한 뒤에야 이름을 안다
            state.update(phase="moving", peer=clean_label(first.get("name")) or state["peer"], os=known_system(first.get("os")) or state["os"])
            reply = asyncio.create_task(channel.receive_json())  # 보내는 동안 상대가 멈추는지 본다
            reply.add_done_callback(_ignore_result)
            add = self._meter(state)
            for index, (file, item) in enumerate(zip(files, offer), 1):
                state.update(index=index, file=item["name"])
                self.changed()
                await self._send_file(channel, file["path"], item["size"], add, reply)
            await channel.send_json({"t": "end"})
            state["phase"] = "saving"
            self.changed()
            async with asyncio.timeout(STALL_TIMEOUT):
                last = await asyncio.shield(reply)
            if last.get("t") != "saved":
                raise Failure("cancelled_by_peer")
            for file in files:
                self._forget(file)
        except asyncio.CancelledError:
            error = "cancelled"
        except Failure as failure:
            error = str(failure)
        except ProtocolError as failure:
            error = "version" if not state["pin"] else "lost"
            log.warning("send: %s", failure)
        except (ConnectionError, TimeoutError):
            error = "lost" if channel else "connect"
            if reply:  # 상대가 멈추고 끊은 것이면 그렇게 알린다
                with contextlib.suppress(Exception):
                    if (await asyncio.wait_for(reply, 1)).get("t") == "cancel":
                        error = "cancelled_by_peer"
        except OSError as failure:
            error = "file"
            log.warning("send: %s", failure)
        finally:
            if reply:
                reply.cancel()
            await self._hang_up(stream, channel if error in ("cancelled", "file") else None)
            self._job = None
            self._finished("send", state["peer"], error, len(files))

    async def _send_file(self, channel: SecureChannel, path: str, size: int, add: Callable[[int], None], reply: asyncio.Task[dict[str, Any]]) -> None:
        with await asyncio.to_thread(open, path, "rb") as file:
            left = size
            while left:
                if reply.done():
                    reply.result()  # 끊겼으면 여기서 ConnectionError가 난다
                    raise Failure("cancelled_by_peer")
                chunk = await asyncio.to_thread(file.read, min(CHUNK, left))
                if not chunk:
                    raise OSError("the file became smaller")
                async with asyncio.timeout(STALL_TIMEOUT):
                    await channel.send_data(chunk)
                left -= len(chunk)
                add(len(chunk))

    async def _hang_up(self, stream: Optional[Stream], cancel: Optional[SecureChannel]) -> None:
        with contextlib.suppress(Exception):
            if cancel:
                async with asyncio.timeout(CANCEL_TIMEOUT):
                    await cancel.send_json({"t": "cancel"})
                    # 읽지 않은 것이 남은 채로 닫으면 연결이 강제로 끊기며 방금 보낸 취소도 사라진다
                    while True:
                        await cancel.stream.read_exactly(1 << 16)
        with contextlib.suppress(Exception):
            if stream:
                await stream.close()

    # ----- 받기 -----
    async def _on_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        address = (writer.get_extra_info("peername") or ("?",))[0]
        await self._receive(TcpStream(reader, writer), address, False)

    async def _on_remote(self, stream: Stream) -> None:
        await self._receive(stream, "tunnel", True)

    async def _receive(self, stream: Stream, address: str, remote: bool) -> None:
        task = asyncio.current_task()
        assert task
        self._tasks.add(task)
        try:
            if self._strangers.total() >= MAX_STRANGERS or self._strangers[address] >= MAX_STRANGERS_PER_ADDRESS:
                return
            self._strangers[address] += 1
            try:
                async with asyncio.timeout(HELLO_TIMEOUT):
                    channel = await start_receiver(stream)
                    offer = parse_offer(await channel.receive_json())
            finally:
                self._strangers[address] -= 1
                self._strangers += Counter()  # 0이 된 주소를 지운다
            await self._consider(channel, offer, address, remote)
        except (ProtocolError, ConnectionError, TimeoutError) as error:
            log.info("receive: %s", error)
        except asyncio.CancelledError:
            pass
        finally:
            self._tasks.discard(task)
            await self._hang_up(stream, None)

    async def _consider(self, channel: SecureChannel, offer: dict[str, Any], address: str, remote: bool) -> None:
        if self.busy:
            await channel.send_json({"t": "decline", "reason": "busy"})
            return
        folder = Path(self.settings.save_path)
        request = {"id": secrets.token_hex(8), "name": offer["name"], "os": offer["os"], "address": "" if remote else address, "remote": remote, "pin": channel.pin,
                   "files": offer["files"][:50], "count": len(offer["files"]), "total": offer["total"]}
        self.request, self._answer = request, asyncio.get_running_loop().create_future()
        self.changed()
        # 답하기 전에 무엇이든 오면 취소했거나 규칙을 어긴 것이다. 내용은 보지 않고 끊는다
        early = asyncio.create_task(channel.receive())
        early.add_done_callback(_ignore_result)
        try:
            done, _ = await asyncio.wait({early, self._answer}, timeout=ANSWER_TIMEOUT, return_when=asyncio.FIRST_COMPLETED)
            if early in done:
                self._publish({"type": "finished", "direction": "receive", "peer": offer["name"], "error": "cancelled_by_peer", "count": 0})
                return
            reason = "timeout" if not done else "" if self._answer.result() else "declined"
            if not reason and not await asyncio.to_thread(_has_space, folder, offer["total"]):
                reason = "space"
                self._publish({"type": "finished", "direction": "receive", "peer": offer["name"], "error": "space", "count": 0})
            if reason:
                await channel.send_json({"t": "decline", "reason": reason})
                return
            self._job = asyncio.current_task()
        finally:
            if not self._job:
                early.cancel()
            self.request = self._answer = None
            self.changed()
        await self._save(channel, offer, folder, early)

    async def _save(self, channel: SecureChannel, offer: dict[str, Any], folder: Path, first: asyncio.Task[tuple[int, bytes]]) -> None:
        state = self._begin("receive", offer["name"], offer["os"], "moving", len(offer["files"]), offer["total"])
        state["pin"] = channel.pin
        add = self._meter(state)
        part: Optional[Part] = None
        saved, error = 0, ""
        pending: Optional[asyncio.Task[tuple[int, bytes]]] = first

        async def receive() -> tuple[int, bytes]:
            nonlocal pending
            async with asyncio.timeout(STALL_TIMEOUT):
                if pending:
                    task, pending = pending, None
                    kind, body = await task
                else:
                    kind, body = await channel.receive()
            if kind == JSON and (message := parse_json(body)).get("t") != "end":
                raise Failure("cancelled_by_peer") if message.get("t") == "cancel" else ProtocolError("unexpected message")
            return kind, body

        try:
            await channel.send_json({"t": "accept", "name": self.settings.name, "os": system_name()})
            for index, item in enumerate(offer["files"], 1):
                state.update(index=index, file=item["name"])
                self.changed()
                part = Part(folder)
                left = item["size"]
                while left:
                    kind, body = await receive()
                    if kind != DATA or not 0 < len(body) <= left:
                        raise ProtocolError("more or less data than promised")
                    await _steady(part.write, body)
                    left -= len(body)
                    add(len(body))
                await _steady(part.finish, item["name"])
                part, saved = None, saved + 1
            if (await receive())[0] != JSON:
                raise ProtocolError("more data than promised")
            await channel.send_json({"t": "saved"})
        except asyncio.CancelledError:
            error = "cancelled"
        except Failure as failure:
            error = str(failure)
        except (ProtocolError, ConnectionError, TimeoutError) as failure:
            error = "lost"
            log.warning("receive: %r", failure)
        except OSError as failure:
            error = "disk"
            log.warning("receive: %s", failure)
        finally:
            if pending:
                pending.cancel()
            if part:
                part.discard()
            if error in ("cancelled", "disk"):
                await self._hang_up(None, channel)
            self._job = None
            self._finished("receive", offer["name"], error if saved < len(offer["files"]) else "", saved)


def _has_space(folder: Path, size: int) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(folder).free >= size + SPARE_DISK
    except OSError:
        return False
