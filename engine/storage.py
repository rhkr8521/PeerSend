"""받은 파일 저장. 기존 파일을 덮어쓰지 않고, 다 받기 전에는 진짜 이름을 쓰지 않는다."""
from __future__ import annotations

import contextlib
import os
import subprocess
import tempfile
import time
from pathlib import Path

from .settings import system_name

PREFIX, SUFFIX = ".peersend-", ".part"


class Part:
    """받는 중인 파일 하나"""

    def __init__(self, folder: Path) -> None:
        handle, path = tempfile.mkstemp(prefix=PREFIX, suffix=SUFFIX, dir=folder)
        self._file, self.path = os.fdopen(handle, "wb", buffering=0), Path(path)

    def write(self, data: bytes) -> None:
        view = memoryview(data)
        while view:
            view = view[self._file.write(view):]

    def discard(self) -> None:
        with contextlib.suppress(OSError):
            self._file.close()
        with contextlib.suppress(OSError):
            self.path.unlink()

    def finish(self, name: str) -> Path:
        self._file.close()
        stem, dot, suffix = name.rpartition(".")
        if not stem:
            stem, dot, suffix = name, "", ""
        for count in range(10000):
            target = self.path.parent / (f"{stem} ({count}){dot}{suffix}" if count else name)
            try:
                os.close(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666))  # 이름을 먼저 차지한다
            except FileExistsError:
                continue
            if os.name != "nt":
                os.chmod(self.path, target.stat().st_mode & 0o777)
            os.replace(self.path, target)
            _mark_downloaded(target)
            return target
        raise FileExistsError(name)


def _mark_downloaded(path: Path) -> None:
    """다른 사람이 보낸 프로그램을 열 때 운영체제가 경고하게 한다."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        if system_name() == "windows":
            with open(f"{path}:Zone.Identifier", "w", encoding="ascii") as file:
                file.write("[ZoneTransfer]\r\nZoneId=3\r\n")
        elif system_name() == "macos":
            value = f"0081;{int(time.time()):08x};PeerSend;"
            subprocess.run(["xattr", "-w", "com.apple.quarantine", value, str(path)], capture_output=True, timeout=5)


def remove_leftovers(folder: Path) -> None:
    """갑자기 꺼져서 남은 조각을 지운다."""
    with contextlib.suppress(OSError):
        for path in folder.glob(f"{PREFIX}*{SUFFIX}"):
            with contextlib.suppress(OSError):
                if time.time() - path.stat().st_mtime > 86400:
                    path.unlink()
