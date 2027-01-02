"""공개 터널을 확인하는 프로그램이 장애를 맞게 적는지 본다: PEERSEND_TUNNEL_BIN=… python tests/status.py"""
import http.server
import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOUR, DAY = 3600_000, 86400_000


class Healthy(http.server.BaseHTTPRequestHandler):
    """살아 있다고만 답하고 전달은 하지 못하는 서버"""

    def do_GET(self):
        good = self.path == "/healthz"
        self.send_response(200 if good else 502)
        self.end_headers()
        self.wfile.write(b'{"ok":true}' if good else b"")

    def log_message(self, *_):
        pass


class Checker:
    def __init__(self, port, online=True, history=None):
        self.folder = Path(tempfile.mkdtemp(prefix="ps-status-"))
        self.port, self.online = port, online
        if history is not None:
            (self.folder / "history.json").write_text(history)
        self.start()

    def start(self):
        healthy = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Healthy)
        threading.Thread(target=healthy.serve_forever, daemon=True).start()
        other = healthy.server_port if self.online else 1
        environment = {"PATH": os.environ["PATH"], "TUNNEL": f"http://127.0.0.1:{self.port}", "DATA": str(self.folder), "INTERVAL": "2", "OTHERS": f"http://127.0.0.1:{other}/healthz"}
        self.process = subprocess.Popen(["node", ROOT / "homepage/status/check.mjs"], env=environment)

    def read(self, name="public/status.json"):
        try:
            return json.loads((self.folder / name).read_text())
        except FileNotFoundError:
            return None

    def until(self, good, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            if (now := self.read()) and good(now):
                return now
            time.sleep(0.1)
        raise AssertionError(f"기다린 결과가 나오지 않음: {self.read()}")

    def stop(self):
        self.process.kill()
        self.process.wait()


def tunnel(port):
    runtime = tempfile.mkdtemp(prefix="ps-")
    process = subprocess.Popen([os.environ["PEERSEND_TUNNEL_BIN"], "serve"], env={"LISTEN": f"127.0.0.1:{port}", "TLS": "off", "RUNTIME_DIRECTORY": runtime}, stderr=subprocess.DEVNULL)
    return process, runtime


def outage():
    """정상 -> 꺼짐 -> 복구"""
    port = 18431
    server, _ = tunnel(port)
    checker = Checker(port)
    try:
        now = checker.until(lambda s: s["now"] == "up")
        assert now["events"] == [] and now["server"] == now["relay"] == 100 and 0 <= now["ms"] < 1000, now
        assert now["days"][-1] == [0, 0] and set(map(str, now["days"][:-1])) == {"None"} and len(now["days"]) == 90, now
        server.kill()
        server.wait()
        now = checker.until(lambda s: s["now"] == "server")
        assert now["ms"] is None and now["events"][0][1:] == [None, "server"] and now["server"] < 100, now
        began = now["events"][0][0]
        checker.until(lambda s: s["now"] == "server" and s["checked"] > now["checked"])
        server, _ = tunnel(port)
        now = checker.until(lambda s: s["now"] == "up")
        assert len(now["events"]) == 1 and now["events"][0][0] == began < now["events"][0][1] <= now["checked"], now
        assert now["days"][-1][0] >= 1 and now["uptime"][0][1] < 100, now
    finally:
        checker.stop()
        server.kill()


def relay_only():
    """서버는 답하지만 파일을 전달하지 못한다"""
    healthy = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Healthy)
    threading.Thread(target=healthy.serve_forever, daemon=True).start()
    checker = Checker(healthy.server_port)
    try:
        now = checker.until(lambda s: s["now"] == "relay")
        assert now["server"] == 100 and now["relay"] == 0 and now["days"][-1][0] == 0 < now["days"][-1][1] and now["events"][0][2] == "relay", now
    finally:
        checker.stop()


def offline():
    """이쪽 인터넷이 끊긴 것을 터널의 장애로 적지 않는다"""
    checker = Checker(1, online=False)
    time.sleep(6)
    assert checker.process.poll() is None and checker.read() is None
    checker.stop()


def history():
    """오래된 기록은 지우고, 확인하지 못한 동안은 장애로 세지 않고, 깨진 파일은 옆에 둔다"""
    now = int(time.time() * 1000)
    hour = now // HOUR
    hours = {str(hour - i): [60, 0, 0] for i in range(1, 100 * 24)}
    hours[str(hour - 48)] = [60, 3, 50]
    old = {"since": now - 100 * DAY, "last": now - 2 * HOUR, "hours": hours, "quarters": {}, "events": [[now - 95 * DAY, now - 95 * DAY + 1, "server"], [now - 3 * HOUR, None, "server"]]}
    port = 18432
    server, runtime = tunnel(port)
    checker = Checker(port, history=json.dumps(old))
    try:
        state = checker.until(lambda s: s["now"] == "up")
        assert state["events"] == [[now - 3 * HOUR, now - 2 * HOUR, "server"]], state["events"]
        assert all(state["days"]) and [day for day in state["days"] if any(day)] == [[1, 2]], state["days"]  # 2초씩 3번과 47번을 분으로 올림
        assert 99.9 < state["relay"] < state["server"] < 100 and state["uptime"][0][1] == 100 > state["uptime"][1][1], state
        assert len(checker.read("history.json")["hours"]) <= 91 * 24 + 1
        status = subprocess.run([os.environ["PEERSEND_TUNNEL_BIN"], "status"], env={"RUNTIME_DIRECTORY": runtime}, capture_output=True, text=True).stdout
        assert "0 waiting" in status and "0 now, 0 since start" in status, status
    finally:
        checker.stop()
        server.kill()
    checker = Checker(1, history='{"broken')
    try:
        checker.until(lambda s: s["now"] == "server")
        assert (checker.folder / "history.json.broken").read_text() == '{"broken'
    finally:
        checker.stop()


failures = []


def run(test):
    try:
        test()
        print("ok", test.__name__, flush=True)
    except BaseException as error:
        failures.append(test.__name__)
        print("FAILED", test.__name__, repr(error)[:1500], flush=True)


threads = [threading.Thread(target=run, args=(test,)) for test in (outage, relay_only, offline, history)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
raise SystemExit(bool(failures))
