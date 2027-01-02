"""멀리 있는 기기와 이어 주는 터널 서버의 클라이언트 (docs/protocol.md 5번)"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import random
import re
import ssl
from typing import Any, Awaitable, Callable, Optional

import aiohttp
import certifi

MAX_MESSAGE = 1024 * 1024 + 64
log = logging.getLogger("peersend")


class TunnelError(Exception):
    """args[0]은 서버가 보낸 error 값이거나 connect"""


class WsStream:
    def __init__(self, session: aiohttp.ClientSession, ws: aiohttp.ClientWebSocketResponse) -> None:
        self._session, self._ws = session, ws
        self._buffer, self._at = b"", 0

    async def read_exactly(self, size: int) -> bytes:
        parts = []
        while size:
            if self._at >= len(self._buffer):
                message = await self._ws.receive()
                if message.type is not aiohttp.WSMsgType.BINARY:
                    raise ConnectionError("connection closed")
                self._buffer, self._at = message.data, 0
                continue
            part = self._buffer[self._at:self._at + size]
            self._at += len(part)
            size -= len(part)
            parts.append(part)
        return b"".join(parts)

    async def write(self, data: bytes) -> None:
        try:
            for at in range(0, len(data), 1024 * 1024):
                await self._ws.send_bytes(data[at:at + 1024 * 1024])
        except (aiohttp.ClientError, OSError, RuntimeError) as error:
            raise ConnectionError("connection closed") from error

    async def close(self) -> None:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self._ws.close(), 3)
        await self._session.close()


async def _open(server: str, hello: dict[str, Any]) -> tuple[aiohttp.ClientSession, aiohttp.ClientWebSocketResponse]:
    # 암호화하지 않은 연결은 이 PC 안에서 시험할 때만 쓴다
    local = re.fullmatch(r"(localhost|127\.0\.0\.1)(:\d+)?", server)
    session = aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=ssl.create_default_context(cafile=certifi.where())), trust_env=True)
    try:
        ws = await asyncio.wait_for(session.ws_connect(f"{'ws' if local else 'wss'}://{server}/v2", heartbeat=30, max_msg_size=MAX_MESSAGE), 15)
        await ws.send_str(json.dumps(hello))
        return session, ws
    except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as error:
        await session.close()
        full = isinstance(error, aiohttp.WSServerHandshakeError) and error.status == 429
        raise TunnelError("too_many" if full else "connect") from error
    except BaseException:
        await session.close()
        raise


async def _expect(ws: aiohttp.ClientWebSocketResponse, kind: str, limit: float) -> dict[str, Any]:
    try:
        reply = await asyncio.wait_for(ws.receive_json(), limit)
    except (asyncio.TimeoutError, TypeError, ValueError, aiohttp.ClientError) as error:
        raise TunnelError("connect") from error
    if not isinstance(reply, dict) or reply.get("t") != kind:
        raise TunnelError(str(reply.get("error") or "connect") if isinstance(reply, dict) else "connect")
    return reply


async def _joined(server: str, hello: dict[str, Any]) -> WsStream:
    session, ws = await _open(server, hello)
    try:
        await _expect(ws, "joined", 25)
    except BaseException:
        await session.close()
        raise
    return WsStream(session, ws)


async def connect(server: str, key: str, code: str) -> WsStream:
    return await _joined(server, {"t": "connect", "key": key, "code": code})


class Listener:
    """서버에 연결해 두고 내 코드로 들어오는 요청을 받는다."""

    def __init__(self, server: str, key: str, incoming: Callable[[WsStream], Awaitable[None]], changed: Callable[[], None]) -> None:
        self.code: Optional[str] = None
        self.status, self.error = "connecting", ""
        self._server, self._key, self._incoming, self._changed = server, key, incoming, changed
        self._resume = ""
        self._task: Optional[asyncio.Task[None]] = None
        self._joins: set[asyncio.Task[None]] = set()

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def _set(self, status: str, error: str = "", code: Optional[str] = None) -> None:
        if (self.status, self.error, self.code) != (status, error, code):
            self.status, self.error, self.code = status, error, code
            self._changed()

    async def _run(self) -> None:
        wait = 1.0
        while True:
            error = "connect"
            try:
                session, ws = await _open(self._server, {"t": "listen", "key": self._key, "resume": self._resume})
                try:
                    ready = await _expect(ws, "ready", 15)
                    code = str(ready.get("code"))
                    if not re.fullmatch(r"\d{6}", code):
                        raise TunnelError("connect")
                    self._resume, wait = str(ready.get("resume") or ""), 1.0
                    self._set("ready", code=code)
                    await self._listen(ws)
                finally:
                    await session.close()
            except TunnelError as failure:
                error = str(failure)
            except Exception as failure:
                log.warning("tunnel: %r", failure)
            self._set("error" if wait > 1 or error != "connect" else "connecting", error)
            # 키가 틀리면 자주 다시 해도 소용없고, 서버가 이 주소를 막을 수 있다
            await asyncio.sleep((300 if error == "denied" else wait) * random.uniform(0.8, 1.2))
            wait = min(wait * 2, 60)

    async def _listen(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        async for message in ws:
            if message.type is not aiohttp.WSMsgType.TEXT:
                return
            try:
                body = json.loads(message.data)
                identifier = body["id"] if body["t"] == "incoming" else None
            except (ValueError, KeyError, TypeError):
                return
            if isinstance(identifier, str) and len(self._joins) < 8:
                task = asyncio.create_task(self._join(identifier))
                self._joins.add(task)  # 전송 중에 서버 연결이 끊겨도 이미 시작한 전송은 계속한다
                task.add_done_callback(self._joins.discard)

    async def _join(self, identifier: str) -> None:
        try:
            stream = await _joined(self._server, {"t": "join", "id": identifier})
        except TunnelError:
            return
        await self._incoming(stream)
