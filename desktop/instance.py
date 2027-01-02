"""한 사용자가 한 번만 켜게 한다. 이미 켜져 있으면 그 프로그램에 창을 열라고 한다."""
from __future__ import annotations

import contextlib
import json
import os
import secrets
import sys
import time
import urllib.request
from pathlib import Path
from typing import IO, Optional

from engine.settings import write_private


class Instance:
    def __init__(self, settings: Path) -> None:
        self.lock_path, self.run_path = settings.with_suffix(".lock"), settings.with_suffix(".run")
        # 화면과 두 번째로 켠 프로그램만 아는 값. 이 값이 없으면 엔진을 쓸 수 없다
        self.key = os.getenv("PEERSEND_WEB_KEY") or secrets.token_urlsafe(32)
        self._lock: Optional[IO[bytes]] = None

    def claim(self) -> bool:
        """처음 켠 것이면 True. 프로그램이 끝나면 운영체제가 잠금을 푼다."""
        file = open(self.lock_path, "ab")
        try:
            if sys.platform == "win32":
                import msvcrt

                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            file.close()
            return False
        self._lock = file
        self.run_path.unlink(missing_ok=True)  # 지난번에 켰을 때의 것
        return True

    def publish(self, port: int) -> None:
        write_private(self.run_path, json.dumps({"port": port, "key": self.key}))

    def withdraw(self) -> None:
        with contextlib.suppress(OSError):
            self.run_path.unlink(missing_ok=True)

    def show_running(self, limit: float = 20) -> bool:
        if sys.platform == "win32":
            import ctypes

            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # 켜져 있는 프로그램의 창이 앞으로 나올 수 있게 한다
        body = json.dumps({"activation": os.getenv("XDG_ACTIVATION_TOKEN") or os.getenv("DESKTOP_STARTUP_ID") or ""}).encode()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 프록시 설정이 있어도 이 PC에 직접 묻는다
        end = time.monotonic() + limit
        while time.monotonic() < end:
            with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
                running = json.loads(self.run_path.read_text(encoding="utf-8"))
                request = urllib.request.Request(f"http://127.0.0.1:{int(running['port'])}/api/show", body, {"Content-Type": "application/json", "X-PeerSend-Key": running["key"]})
                with opener.open(request, timeout=5):
                    return True
            time.sleep(0.2)
        return False
