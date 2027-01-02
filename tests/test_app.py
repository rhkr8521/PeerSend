import asyncio
import json
import time

import aiohttp
import pytest
import uvicorn

from conftest import free_port, until
from engine import app as app_module
from engine import dialogs


@pytest.fixture
def aiohttp_reply():
    from contextlib import asynccontextmanager

    from aiohttp import web

    @asynccontextmanager
    async def serve(body):
        async def handler(_):
            return web.Response(text=body)

        app, port = web.Application(), free_port()
        app.router.add_get("/version.json", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", port).start()
        yield f"http://127.0.0.1:{port}/version.json"
        await runner.cleanup()

    return serve


@pytest.fixture
async def site(make, tmp_path, monkeypatch):
    web = tmp_path / "web" / "dist"
    web.mkdir(parents=True)
    (web / "index.html").write_text("<title>home</title>")
    (web / "app.js").write_text("1")
    (tmp_path / "secret.txt").write_text("TOP SECRET")
    monkeypatch.setattr(app_module, "web_folder", lambda: web)
    monkeypatch.setattr(app_module.update, "URL", "http://127.0.0.1:1/version.json")  # 시험이 인터넷에 묻지 않게
    engine, port, stopped = await make("PC"), free_port(), []
    app = app_module.create_app(port, engine=engine, exit_when_idle=lambda: stopped.append(time.monotonic()))
    engine.start = lambda: asyncio.sleep(0)  # make가 이미 켰다
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None))
    task = asyncio.create_task(server.serve())
    await until(lambda: server.started)
    async with aiohttp.ClientSession(f"http://127.0.0.1:{port}") as client:
        origin = {"Origin": f"http://127.0.0.1:{port}"}
        async with client.post("/api/token", headers=origin) as reply:
            token = (await reply.json())["token"]
        yield type("Site", (), {"engine": engine, "port": port, "client": client, "origin": origin, "auth": {**origin, "X-PeerSend-Token": token}, "token": token, "stopped": stopped})
    server.should_exit = True
    await task


async def raw(port, request):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(request.encode())
    data = await asyncio.wait_for(reader.read(), 3)
    writer.close()
    return data


async def test_other_websites_are_refused(site):
    for headers in ({"Host": "evil.example"}, {"Host": f"evil.example:{site.port}"}, {"Host": "127.0.0.1"}, {"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": "http://localhost:5173"}):
        for path in ("/api/token", "/api/send"):
            async with site.client.post(path, headers={**site.auth, **headers}, json={}) as reply:
                assert reply.status == 403, headers
                assert "Access-Control-Allow-Origin" not in reply.headers
        async with site.client.get("/", headers=headers) as reply:
            assert reply.status == 403
        with pytest.raises(aiohttp.WSServerHandshakeError):
            await site.client.ws_connect("/api/events", headers={**site.origin, **headers})
    async with site.client.post("/api/token") as reply:
        assert reply.status == 403


async def test_no_website_can_control_the_engine(site):
    for origin in ("https://send.peersend.kro.kr", "https://www.peersend.kro.kr"):
        for method in ("OPTIONS", "POST", "GET"):
            async with site.client.request(method, "/api/token", headers={"Origin": origin, "Access-Control-Request-Method": "POST"}) as reply:
                assert reply.status == 403 and "Access-Control-Allow-Origin" not in reply.headers


async def test_new_version_is_shown(site, aiohttp_reply):
    from engine import update

    assert [update.newer(value, "2.0.9") for value in ("2.0.10", "2.0.9", "1.9.9", "3.0.0", "9", "<b>", None, "2.0.10\n")] == ["2.0.10", "", "", "3.0.0", "", "", "", ""]
    for body, shown in (('{"version": "99.0.0"}', "99.0.0"), ('{"version": "1.0.0"}', ""), ("[]", ""), ("oops", "")):
        site.engine.latest = ""
        async with aiohttp_reply(body) as url:
            update.URL = url
            task = asyncio.create_task(update.watch(site.engine.set_latest))
            await asyncio.sleep(0.3)
            task.cancel()
        assert site.engine.state()["latest"] == shown


async def test_everything_needs_the_token(site):
    for method, path in (("get", "state"), ("post", "refresh"), ("post", "name"), ("post", "remote"), ("post", "folder"), ("post", "folder/open"), ("post", "files"), ("put", "files"), ("delete", "files"),
                         ("delete", "files/x"), ("post", "send"), ("post", "answer"), ("post", "cancel")):
        for headers in (site.origin, {**site.origin, "X-PeerSend-Token": "wrong"}):
            async with site.client.request(method, f"/api/{path}", headers=headers) as reply:
                assert reply.status == 401, path


async def test_files_outside_the_web_folder_cannot_be_read(site, tmp_path):
    for path in ("/../../secret.txt", "/..%2f..%2fsecret.txt", "/%2e%2e/%2e%2e/secret.txt", f"/{tmp_path}/secret.txt", f"/%2f{tmp_path}/secret.txt", "/..%5c..%5csecret.txt", "/....//secret.txt"):
        reply = await raw(site.port, f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{site.port}\r\nConnection: close\r\n\r\n")
        assert b"SECRET" not in reply and b"HTTP/1.1" in reply, path
    for path, status in (("/", 200), ("/app.js", 200), ("/some/page", 200), ("/missing.js", 404), ("/api/none", 404)):
        async with site.client.get(path) as reply:
            assert reply.status == status, path
            assert "frame-ancestors 'none'" in reply.headers["Content-Security-Policy"]


async def test_whole_flow_over_the_api(site, make, tmp_path):
    phone = await make("phone")
    async with site.client.ws_connect("/api/events", headers=site.origin) as ws:
        await ws.send_json({"token": site.token})
        assert (await ws.receive_json(timeout=3))["state"]["name"] == "PC"
        for name in ("사진 100%25.jpg", "../../evil.sh"):
            async with site.client.put("/api/files", params={"name": name}, data=b"12345", headers=site.auth) as reply:
                assert reply.status == 200
        async with site.client.get("/api/state", headers=site.auth) as reply:
            files = (await reply.json())["files"]
        assert [(file["name"], file["size"]) for file in files] == [("사진 100%25.jpg", 5), ("evil.sh", 5)]
        assert "path" not in files[0]
        async with site.client.delete(f"/api/files/{files[1]['id']}", headers=site.auth) as reply:
            assert reply.status == 200
        async with site.client.post("/api/send", json={"peer": "nobody"}, headers=site.auth) as reply:
            assert reply.status == 400 and await reply.json() == {"error": "gone"}
        async with site.client.post("/api/send", json={"peer": "phone"}, headers=site.auth) as reply:
            assert reply.status == 200
        phone.answer((await until(lambda: phone.request))["id"], True)
        while (event := await ws.receive_json(timeout=5))["type"] != "finished":
            pass
        assert event == {"type": "finished", "direction": "send", "peer": "phone", "error": "", "count": 1}
        assert (await ws.receive_json(timeout=3))["state"]["files"] == []
    assert (tmp_path / "phone" / "사진 100%25.jpg").read_bytes() == b"12345"


async def test_events_need_the_token(site):
    for hello in ({"token": "wrong"}, [], {"token": None}, "text"):
        async with site.client.ws_connect("/api/events", headers=site.origin) as ws:
            await ws.send_str(json.dumps(hello))
            assert (await ws.receive(timeout=3)).type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED)


async def test_only_the_system_dialog_sets_the_folder(site, tmp_path, monkeypatch):
    monkeypatch.setattr(dialogs, "choose", lambda folder, files: [])
    async with site.client.post("/api/folder", json={"path": "/etc"}, headers=site.auth) as reply:
        assert reply.status == 200
    assert site.engine.settings.save_path == str(tmp_path / "PC")
    monkeypatch.setattr(dialogs, "choose", lambda folder, files: [str(tmp_path)])
    async with site.client.post("/api/folder", headers=site.auth) as reply:
        assert reply.status == 200
    assert site.engine.settings.save_path == str(tmp_path)


async def test_exits_after_the_last_screen_closes(site, monkeypatch):
    monkeypatch.setattr(app_module, "IDLE_EXIT", 0.5)
    async with site.client.ws_connect("/api/events", headers=site.origin) as ws:
        await ws.send_json({"token": site.token})
        await ws.receive_json(timeout=3)
        await asyncio.sleep(1.6)
        assert not site.stopped
    await until(lambda: site.stopped, 5)
