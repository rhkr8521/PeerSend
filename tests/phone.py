"""앱 시험에서 터널 서버와 PC를 맡는다 (android_device.py, ios_device.py)"""
import json
import os
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Output:
    """나오는 글을 한 줄씩 기다린다."""

    def __init__(self, process):
        self.process = process
        self.seen = []
        self._found = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.process.stdout:
            self.seen.append(f"{time.strftime('%H:%M:%S')} {line.rstrip()}")
            self._found.put(line.rstrip("\n"))
        self._found.put(None)

    def until(self, what, match, limit=150):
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
        raise SystemExit(f"timed out: {what}")


class Computer:
    def __init__(self, folder, *options):
        self.inbox = folder / "inbox"
        self.inbox.mkdir(parents=True)
        # macOS는 허락받지 않은 프로그램의 로컬 네트워크를 막는다
        root = ["sudo", "-n"] if "--near" in options and sys.platform == "darwin" else []
        command = [*root, sys.executable, str(ROOT / "tests/peer.py"), str(self.inbox), *options]
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self._output = Output(self.process)

    @property
    def seen(self):
        return self._output.seen

    def event(self, name):
        def match(line):
            value = json.loads(line)
            return value if value["event"] == name else None
        return self._output.until(f"computer {name}", match)

    def tell(self, **order):
        self.process.stdin.write(json.dumps(order) + "\n")
        self.process.stdin.flush()


class Bench:
    def __init__(self):
        self.folder = Path(tempfile.mkdtemp())
        self.port = free_port()
        self.server = f"127.0.0.1:{self.port}"
        self._relay = subprocess.Popen([os.environ["PEERSEND_TUNNEL_BIN"], "serve"], stderr=subprocess.DEVNULL,
                                       env={"LISTEN": self.server, "TLS": "off", "ACCESS_KEY": "", "RUNTIME_DIRECTORY": str(self.folder)})
        time.sleep(1)
        self.computer = Computer(self.folder / "computer", self.server)
        self.code = self.computer.event("code")["value"]
        self._extra = []

    def near(self):
        """같은 네트워크에 자기를 알리는 PC"""
        self._extra.append(Computer(self.folder / "near", "--near"))
        return self._extra[-1]

    def close(self):
        self._relay.kill()
        for computer in [self.computer, *self._extra]:
            computer.process.stdin.close()  # 입력이 끝나면 스스로 끝낸다
