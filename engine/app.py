"""화면과 엔진을 잇는 웹 API. 이 PC의 브라우저만, 정해진 주소의 화면만 쓸 수 있다."""
from __future__ import annotations

import asyncio
import os
import secrets
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import unquote

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import dialogs
from .engine import Engine, Failure
from .version import ENGINE_VERSION

PUBLIC_UI = "https://send.peersend.kro.kr"
IDLE_EXIT = float(os.getenv("PEERSEND_IDLE_EXIT_SECONDS", "15"))  # 화면이 모두 닫히고 나서
FIRST_EXIT = 180.0  # 켰는데 아무 화면도 열리지 않을 때
CONTENT_POLICY = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def web_folder() -> Path:
    return Path(getattr(sys, "_MEIPASS", "") or Path(__file__).resolve().parent.parent) / "web" / "dist"


class Guard:
    """다른 웹사이트가 이 PC의 엔진을 부르지 못하게 한다.

    Host를 보지 않으면 악성 사이트가 자기 도메인을 127.0.0.1로 바꿔(DNS rebinding) 같은 사이트인 척할 수 있다.
    """

    def __init__(self, app: Any, hosts: set[str], origins: set[str]) -> None:
        self.app, self.hosts, self.origins = app, hosts, origins

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] in ("http", "websocket"):
            headers = Headers(scope=scope)
            origins = headers.getlist("origin")
            hosts = headers.getlist("host")
            if len(hosts) != 1 or hosts[0].lower() not in self.hosts or any(origin not in self.origins for origin in origins):
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                else:
                    await PlainTextResponse("Forbidden", 403)(scope, receive, send)
                return

        async def secure(message: Any) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message["headers"], (b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"no-referrer"),
                                      (b"content-security-policy", CONTENT_POLICY.encode())]
            await send(message)
        await self.app(scope, receive, secure)


class Files(StaticFiles):
    """화면 파일. 없는 경로는 첫 화면으로 보낸다. 폴더 밖은 StaticFiles가 막는다."""

    async def get_response(self, path: str, scope: Any) -> Any:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code != 404 or path.startswith("api") or "." in path.rsplit("/", 1)[-1]:
                raise
            return await super().get_response("index.html", scope)


class SendBody(BaseModel):
    peer: str = Field("", max_length=100)
    code: str = Field("", max_length=20)


class AnswerBody(BaseModel):
    id: str = Field(max_length=100)
    accept: bool


class NameBody(BaseModel):
    name: str = Field(max_length=200)


class RemoteBody(BaseModel):
    on: bool
    server: str = Field("", max_length=300)
    key: Optional[str] = Field(None, max_length=200)  # 없으면 저장된 키를 그대로 쓴다


def create_app(port: int = 8765, engine: Optional[Engine] = None, exit_when_idle: Optional[Callable[[], None]] = None) -> FastAPI:
    token = secrets.token_urlsafe(32)
    engine = engine or Engine()
    screens = 0
    empty_since, had_screen = time.monotonic(), False

    async def watch_idle() -> None:
        while exit_when_idle:
            await asyncio.sleep(1)
            if not screens and not engine.busy and time.monotonic() - empty_since > (IDLE_EXIT if had_screen else FIRST_EXIT):
                exit_when_idle()
                return

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await engine.start()
        idle = asyncio.create_task(watch_idle())
        try:
            yield
        finally:
            idle.cancel()
            await engine.stop()

    own = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {PUBLIC_UI, *(f"http://{host}" for host in own)}
    if development := os.getenv("PEERSEND_DEV_ORIGIN"):
        origins.add(development)

    app = FastAPI(title="PeerSend", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=sorted(origins), allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Content-Type", "X-PeerSend-Token"], allow_private_network=True)
    app.add_middleware(Guard, hosts=own, origins=origins)

    @app.exception_handler(Failure)
    async def failed(_: Request, error: Failure) -> JSONResponse:
        return JSONResponse({"error": str(error)}, 400)

    def signed_in(request: Request) -> None:
        if not secrets.compare_digest(request.headers.get("x-peersend-token", "").encode(), token.encode()):
            raise HTTPException(401)

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"ok": True, "product": "PeerSend Engine", "version": ENGINE_VERSION}

    @app.post("/api/token")
    async def get_token(request: Request) -> dict[str, str]:
        # Origin은 브라우저가 적고 웹 페이지가 꾸며 낼 수 없다. 허용한 화면이 아니면 Guard가 이미 막았다
        if "origin" not in request.headers:
            raise HTTPException(403)
        return {"token": token}

    api = Depends(signed_in)

    @app.get("/api/state", dependencies=[api])
    async def state() -> dict[str, Any]:
        return engine.state()

    @app.post("/api/refresh", dependencies=[api])
    async def refresh() -> None:
        engine.refresh()

    @app.post("/api/name", dependencies=[api])
    async def name(body: NameBody) -> None:
        engine.set_name(body.name)

    @app.post("/api/remote", dependencies=[api])
    async def remote(body: RemoteBody) -> None:
        await engine.set_remote(body.on, body.server, body.key)

    @app.post("/api/folder", dependencies=[api])
    async def folder() -> None:
        for path in await asyncio.to_thread(dialogs.choose, engine.settings.save_path, False):
            engine.set_save_path(path)

    @app.post("/api/files", dependencies=[api])
    async def choose_files() -> None:
        engine.add_paths(await asyncio.to_thread(dialogs.choose, str(Path.home()), True))

    @app.put("/api/files", dependencies=[api])
    async def upload(request: Request) -> None:
        await engine.add_upload(unquote(request.query_params.get("name", "")), request.stream())

    @app.delete("/api/files", dependencies=[api])
    async def clear() -> None:
        engine.clear_files()

    @app.delete("/api/files/{identifier}", dependencies=[api])
    async def remove(identifier: str) -> None:
        engine.remove_file(identifier)

    @app.post("/api/send", dependencies=[api])
    async def send(body: SendBody) -> None:
        engine.send(body.peer, body.code)

    @app.post("/api/answer", dependencies=[api])
    async def answer(body: AnswerBody) -> None:
        engine.answer(body.id, body.accept)

    @app.post("/api/cancel", dependencies=[api])
    async def cancel() -> None:
        engine.cancel()

    @app.websocket("/api/events")
    async def events(ws: WebSocket) -> None:
        nonlocal screens, empty_since, had_screen
        await ws.accept()
        try:
            async with asyncio.timeout(10):
                hello = await ws.receive_json()
            if not isinstance(hello, dict) or not secrets.compare_digest(str(hello.get("token")).encode(), token.encode()):
                await ws.close(1008)
                return
        except (TimeoutError, ValueError, KeyError, WebSocketDisconnect, RuntimeError):
            return
        screens, had_screen = screens + 1, True
        gone = asyncio.create_task(_until_closed(ws))
        try:
            async with engine.watch() as watcher:
                while True:
                    waiting = asyncio.create_task(watcher.get())
                    await asyncio.wait({waiting, gone}, return_when=asyncio.FIRST_COMPLETED)
                    if gone.done():
                        waiting.cancel()
                        break
                    event = waiting.result()
                    if event["type"] == "changed":
                        await ws.send_json({"type": "state", "state": engine.state()})
                        await asyncio.sleep(0.1)  # 1초에 열 번이면 충분하다
                    else:
                        await ws.send_json(event)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            gone.cancel()
            screens -= 1
            empty_since = time.monotonic()

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
    async def unknown(path: str) -> None:
        raise HTTPException(404)

    if web_folder().is_dir():
        app.mount("/", Files(directory=web_folder(), html=True))
    return app


async def _until_closed(ws: WebSocket) -> None:
    try:
        while True:
            await ws.receive_text()
    except (WebSocketDisconnect, KeyError, RuntimeError):
        pass
