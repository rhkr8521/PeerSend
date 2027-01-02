"""묶은 프로그램이 실제로 켜지고 창이 열리는지 본다: python tests/smoke_program.py 실행파일 [PeerSend.app]

창 안의 화면이 엔진에 연결해야 통과한다. 화면이 있는 PC(CI)에서만 쓴다.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

program, bundle = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None
work = Path(tempfile.mkdtemp())
env = {**os.environ, "PEERSEND_CONFIG": str(work / "settings.json"), "PEERSEND_VERSION_URL": "http://127.0.0.1:1/", "PEERSEND_TUNNEL": "127.0.0.1:1"}
running = work / "settings.run"


def ask(path: str, method: str = "GET", body: object = None, **headers: str) -> bytes:
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(f"{BASE}{path}", data, {"Content-Type": "application/json", **headers}, method=method), timeout=5) as reply:
        return reply.read()


def wait(what: str, ready, limit: float = 60) -> None:
    end = time.time() + limit
    while time.time() < end:
        try:
            if ready():
                print("ok", what, flush=True)
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(0.2)
    logs = [Path.home() / ".peersend/logs/startup-error.log", Path(os.getenv("LOCALAPPDATA", work)) / "PeerSend/logs/startup-error.log"]
    raise SystemExit(f"failed: {what}\n" + "".join(log.read_text(errors="replace") for log in logs if log.exists()))


def state() -> dict:
    return json.loads(ask("/api/state", **AUTH))


def shown() -> bool:
    program_state = state()["program"]
    return program_state["background"] is not None and program_state["screens"] == 1


def launch(*arguments: str) -> None:
    if bundle:  # macOS는 새로 실행하지 않고 켜져 있는 프로그램에 신호를 보낸다
        subprocess.run(["open", *(arguments or [bundle])], check=True)
    else:
        assert subprocess.run([program, *arguments], env=env, timeout=60).returncode == 0


if bundle:
    variables = [part for key in env if key.startswith("PEERSEND_") for part in ("--env", f"{key}={env[key]}")]
    first = None
    subprocess.run(["open", *variables, bundle], check=True)
else:
    first = subprocess.Popen([program], env=env)
try:
    wait("starts", lambda: json.loads(running.read_text())["port"])
    info = json.loads(running.read_text())
    BASE = f"http://127.0.0.1:{info['port']}"
    wait("answers", lambda: json.loads(ask("/api/health"))["product"] == "PeerSend Engine")
    try:
        ask("/api/token", "POST", Origin=BASE)
        raise SystemExit("failed: the key is not needed")
    except urllib.error.HTTPError as error:
        assert error.code == 403
    AUTH = {"X-PeerSend-Token": json.loads(ask("/api/token", "POST", Origin=BASE, **{"X-PeerSend-Key": info["key"]}))["token"]}
    now = state()
    assert now["name"] and now["savePath"] and now["version"] in Path("engine/version.py").read_text(encoding="utf-8")
    print("ok", "shows", now["version"], now["os"], flush=True)
    wait("the window shows the screen", shown)

    launch()
    time.sleep(2)
    assert shown(), state()["program"]
    print("ok", "clicking it again keeps one window", flush=True)
    launch("peersend://launch")
    time.sleep(2)
    assert shown(), state()["program"]
    print("ok", "a link keeps one window", flush=True)

    assert now["program"]["autostart"] is False
    ask("/api/program", "POST", {"autostart": True}, **AUTH)
    assert state()["program"]["autostart"] is True
    ask("/api/program", "POST", {"autostart": False}, **AUTH)
    assert state()["program"]["autostart"] is False
    print("ok", "open at login can be switched", flush=True)

    def stopped() -> bool:
        try:
            ask("/api/health")
        except OSError:
            return not running.exists()
        return False

    if bundle:
        subprocess.run(["osascript", "-e", 'tell application id "com.rhkr8521.peersend.desktop" to quit'], check=True, timeout=30)
    else:
        ask("/api/quit", "POST", **AUTH)
    wait("quits", stopped, 20)
    if first:
        assert first.wait(20) == 0
finally:
    if first and first.poll() is None:
        first.terminate()
