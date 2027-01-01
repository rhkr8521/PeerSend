"""연결된 Android 기기나 에뮬레이터에서 앱을 시험한다. 앱과 시험 앱을 먼저 설치해 둔다.

PEERSEND_TUNNEL_BIN=... python tests/android_device.py
"""
import hashlib
import json
import os
import queue
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

PACKAGE = "com.rhkr8521.p2ptransfer"
ROOT = Path(__file__).resolve().parent.parent


def adb(*command, check=True):
    return subprocess.run(["adb", *command], check=check, capture_output=True, text=True).stdout


def lines(process, found):
    for line in process.stdout:
        found.put(line.rstrip("\n"))
    found.put(None)


class Output:
    def __init__(self, command, **options):
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf-8", **options)
        self._found = queue.Queue()
        threading.Thread(target=lines, args=(self.process, self._found), daemon=True).start()

    def until(self, match, limit=120):
        end = time.monotonic() + limit
        while (left := end - time.monotonic()) > 0:
            try:
                line = self._found.get(timeout=left)
            except queue.Empty:
                break
            if line is None:
                break
            if (value := match(line)) is not None:
                return value
        raise SystemExit(f"timed out: {match.__name__}")


def main():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    folder = Path(tempfile.mkdtemp())
    (folder / "inbox").mkdir()
    relay = subprocess.Popen([os.environ["PEERSEND_TUNNEL_BIN"], "serve"], env={"LISTEN": f"127.0.0.1:{port}", "TLS": "off", "ACCESS_KEY": "", "RUNTIME_DIRECTORY": str(folder)}, stderr=subprocess.DEVNULL)
    time.sleep(1)
    computer = Output([sys.executable, str(ROOT / "tests/peer.py"), str(folder / "inbox"), f"127.0.0.1:{port}"], stdin=subprocess.PIPE)

    def event(name):
        def match(line):
            value = json.loads(line)
            return value if value["event"] == name else None
        match.__name__ = f"computer {name}"
        return computer.until(match)

    def tell(**order):
        computer.process.stdin.write(json.dumps(order) + "\n")
        computer.process.stdin.flush()

    code = event("code")["value"]
    adb("reverse", f"tcp:{port}", f"tcp:{port}")
    forwarded = int(adb("forward", "tcp:0", "tcp:37021"))
    adb("shell", "pm", "clear", PACKAGE)
    adb("shell", "pm", "grant", PACKAGE, "android.permission.POST_NOTIFICATIONS", check=False)
    adb("logcat", "-c")
    phone = Output(["adb", "logcat", "-s", "-v", "raw", "PeerSendTest"])
    test = subprocess.Popen(["adb", "shell", "am", "instrument", "-w", "-e", "server", f"127.0.0.1:{port}", "-e", "code", code, "-e", "class", f"{PACKAGE}.RealTransferTest",
                             f"{PACKAGE}.test/androidx.test.runner.AndroidJUnitRunner"], stdout=subprocess.PIPE, text=True)
    try:
        def said(word):
            def match(line):
                return line.split() if line.split()[:1] == [word] else None
            match.__name__ = f"phone {word}"
            return phone.until(match)

        file = folder / "from-computer.jpg"
        file.write_bytes(os.urandom(30_000_001))
        digest = hashlib.sha256(file.read_bytes()).hexdigest()
        tell(send=[str(file)], code=said("code")[1])
        for way in ("tunnel", "direct"):
            said("request")
            saved = said("saved")
            assert saved[1] == way and saved[-1] == digest, saved
            assert event("finished")["error"] == ""
            print("ok received by the phone:", way, flush=True)
            if way == "tunnel":
                tell(send=[str(file)], port=forwarded)
        request = event("request")["value"]
        assert request["os"] == "android" and request["remote"], request
        tell(answer=True)
        digest = said("sent")[1]
        assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in (folder / "inbox").iterdir()] == [digest]
        print("ok sent by the phone", flush=True)
    finally:
        output, _ = test.communicate(timeout=180)
        print(output)
        if not re.search(r"^OK \(\d+ tests?\)", output, re.M):
            print(adb("logcat", "-d", "-t", "400", check=False))
        for process in (relay, computer.process, phone.process):
            process.kill()
    if not re.search(r"^OK \(2 tests\)", output, re.M):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
