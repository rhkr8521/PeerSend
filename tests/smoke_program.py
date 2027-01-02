"""묶은 프로그램이 실제로 켜지는지 본다: python tests/smoke_program.py 실행파일 [PeerSend.app]"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PORT = 18765
BASE = f"http://127.0.0.1:{PORT}"
program, bundle = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None
work = Path(tempfile.mkdtemp())
record, opened = work / "browser.py", work / "opened.txt"
record.write_text(f"import sys\nopen({str(opened)!r}, 'a').write(sys.argv[1] + '\\n')\n")
env = {**os.environ, "PEERSEND_WEB_PORT": str(PORT), "PEERSEND_IDLE_EXIT_SECONDS": "600", "PEERSEND_VERSION_URL": "http://127.0.0.1:1/",
       "PEERSEND_TUNNEL": "127.0.0.1:1", "BROWSER": f"{Path(sys.executable).as_posix()} {record.as_posix()} %s"}


def count() -> int:
    return len(opened.read_text().splitlines()) if opened.exists() else 0


def ask(path: str, method: str = "GET", **headers: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(BASE + path, method=method, headers=headers), timeout=5) as reply:
        return reply.read()


def wait(what: str, ready, limit: float = 60) -> None:
    end = time.time() + limit
    while time.time() < end:
        try:
            if ready():
                print("ok", what, flush=True)
                return
        except OSError:
            pass
        time.sleep(0.2)
    log = Path.home() / ".peersend" / "logs" / "startup-error.log"
    raise SystemExit(f"failed: {what}\n{log.read_text() if log.exists() else ''}")


if bundle:
    variables = [part for key in env if key.startswith("PEERSEND_") or key == "BROWSER" for part in ("--env", f"{key}={env[key]}")]
    first = None
    subprocess.run(["open", *variables, bundle], check=True)
else:
    first = subprocess.Popen([program], env=env)
try:
    wait("starts", lambda: json.loads(ask("/api/health"))["product"] == "PeerSend Engine")
    wait("opens the screen", lambda: opened.read_text().splitlines() == [BASE])
    page = ask("/").decode()
    script = page.split('src="/assets/')[1].split('"')[0]
    assert len(ask(f"/assets/{script}")) > 100_000
    token = json.loads(ask("/api/token", "POST", Origin=BASE))["token"]
    state = json.loads(ask("/api/state", **{"X-PeerSend-Token": token}))
    assert state["name"] and state["savePath"] and state["version"] in Path("engine/version.py").read_text()
    print("ok", "shows", state["version"], state["os"], flush=True)

    if bundle:  # macOS는 새로 실행하지 않고 켜져 있는 프로그램에 신호를 보낸다
        subprocess.run(["open", bundle], check=True)
        wait("opens the screen when clicked again", lambda: count() == 2)
        subprocess.run(["open", "peersend://launch"], check=True)
        wait("opens the screen from a link", lambda: count() == 3)
        subprocess.run(["open", "peersend://reconnect"], check=True)
    else:
        assert subprocess.run([program], env=env, timeout=60).returncode == 0
        wait("opens the screen when clicked again", lambda: count() == 2)
        assert subprocess.run([program, "peersend://launch"], env=env, timeout=60).returncode == 0
        wait("opens the screen from a link", lambda: count() == 3)
        assert subprocess.run([program, "peersend://reconnect"], env=env, timeout=60).returncode == 0
    time.sleep(2)
    assert count() == 3, opened.read_text()
    print("ok", "reconnecting opens nothing", flush=True)

    if bundle:
        subprocess.run(["osascript", "-e", 'tell application id "com.rhkr8521.peersend.desktop" to quit'], check=True, timeout=30)

        def stopped() -> bool:
            try:
                ask("/api/health")
            except OSError:
                return True
            return False

        wait("quits", stopped, 20)
finally:
    if first:
        first.terminate()
