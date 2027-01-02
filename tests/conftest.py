import asyncio
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import aiohttp
import pytest
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from desktop import Desktop  # noqa: E402
from engine import app as app_module, discovery, engine as engine_module, settings as settings_module  # noqa: E402


class NoDiscovery:
    """시험 중에 실제 네트워크로 알리지 않는다."""

    def __init__(self, name, system, port, changed):
        self.peers, self.addresses, self.id = {}, ["127.0.0.1"], "0" * 16

    def start(self): ...
    def refresh(self): ...
    async def stop(self): ...
    def forget(self, peer): self.peers.pop(peer, None)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


async def until(check, limit=10.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if value := check():
            return value
        await asyncio.sleep(0.01)
    raise AssertionError("timed out")


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(discovery, "Discovery", NoDiscovery)
    monkeypatch.setattr(settings_module.Settings, "save_key", lambda self, value: setattr(self, "key", value))
    monkeypatch.setattr(settings_module.Settings, "_load_key", lambda self: "")


@pytest.fixture
async def make(tmp_path):
    """이름이 붙은 엔진을 켠다. 받은 파일은 tmp_path/이름에 저장된다."""
    engines = []

    async def start(name, **values):
        folder = tmp_path / name
        folder.mkdir()
        config = settings_module.Settings(path=tmp_path / f"{name}.json", name=name, save_path=str(folder), remote=False)
        for key, value in values.items():
            setattr(config, key, value)
        engine = engine_module.Engine(config, port=0)
        engine.log = []
        publish = engine._publish
        engine._publish = lambda event: (engine.log.append(event) if event["type"] == "finished" else None, publish(event))
        await engine.start()
        engines.append(engine)
        for other in engines:
            for target in engines:
                if other is not target:
                    other.discovery.peers[target.settings.name] = {"name": target.settings.name, "os": "linux", "addresses": ["127.0.0.1"], "port": target.listening}
        return engine

    yield start
    for engine in engines:
        await engine.stop()


@pytest.fixture
def relay():
    """Go로 만든 진짜 터널 서버. PEERSEND_TUNNEL_BIN이 없으면 건너뛴다."""
    binary = os.getenv("PEERSEND_TUNNEL_BIN")
    if not binary or not shutil.which(binary):
        pytest.skip("PEERSEND_TUNNEL_BIN is not set")
    processes = []

    def start(key="", port=0):
        port = port or free_port()
        runtime = f"/tmp/ps-{port}"
        os.makedirs(runtime, exist_ok=True)
        environment = {"LISTEN": f"127.0.0.1:{port}", "TLS": "off", "ACCESS_KEY": key, "RUNTIME_DIRECTORY": runtime}
        process = subprocess.Popen([binary, "serve"], env=environment, stderr=subprocess.DEVNULL)
        processes.append((process, runtime))
        for _ in range(200):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    return f"127.0.0.1:{port}", process
            time.sleep(0.02)
        raise AssertionError("the relay did not start")

    yield start
    for process, runtime in processes:
        process.kill()
        process.wait()
        shutil.rmtree(runtime, ignore_errors=True)


KEY = "key-for-the-window"


class FakeShell:
    """창 대신 지시를 적어 둔다"""

    def __init__(self):
        self.sent, self.opened, self.tell = [], [], None

    def start(self, tell):
        self.tell = tell

    def send(self, message):
        self.sent.append(message)

    def stop(self):
        pass

    def last(self, kind):
        return next((message for message in reversed(self.sent) if message["do"] == kind), None)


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
    shell = FakeShell()
    monkeypatch.setattr("desktop.webbrowser.open", shell.opened.append)
    desktop = Desktop(engine, f"http://127.0.0.1:{port}", KEY, shell, lambda: stopped.append(time.monotonic()))
    app = app_module.create_app(port, engine, KEY, desktop, exit_when_idle=lambda: stopped.append(time.monotonic()))
    engine.start = lambda: asyncio.sleep(0)  # make가 이미 켰다
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None))
    task = asyncio.create_task(server.serve())
    await until(lambda: server.started)
    async with aiohttp.ClientSession(f"http://127.0.0.1:{port}") as client:
        origin = {"Origin": f"http://127.0.0.1:{port}"}
        async with client.post("/api/token", headers={**origin, "X-PeerSend-Key": KEY}) as reply:
            token = (await reply.json())["token"]
        yield type("Site", (), {"engine": engine, "port": port, "client": client, "origin": origin, "auth": {**origin, "X-PeerSend-Token": token}, "token": token, "stopped": stopped, "shell": shell, "desktop": desktop})
    server.should_exit = True
    await task
