"""운영체제의 파일 고르기 창. 웹 화면은 경로를 직접 정할 수 없고 이 창으로만 고른다."""
from __future__ import annotations

import subprocess
import threading

from .settings import system_name

_one = threading.Lock()


def _apple(script: str, folder: str) -> list[str]:
    # 경로는 스크립트에 끼워 넣지 않고 인자로 넘긴다
    source = f"on run argv\nset here to POSIX file (item 1 of argv)\n{script}\nend run"
    result = subprocess.run(["osascript", "-e", source, folder], capture_output=True, text=True, check=False)
    return [line for line in result.stdout.splitlines() if line.strip()] if result.returncode == 0 else []


def _tk(folder: str, files: bool) -> list[str]:
    import tkinter
    from tkinter import filedialog

    root = tkinter.Tk()
    try:
        root.withdraw()
        root.attributes("-topmost", True)
        root.update()
        if files:
            return list(filedialog.askopenfilenames(parent=root, title="PeerSend", initialdir=folder))
        path = filedialog.askdirectory(parent=root, title="PeerSend", initialdir=folder)
        return [path] if path else []
    finally:
        root.destroy()


def choose(folder: str, files: bool) -> list[str]:
    """취소하면 빈 목록. 창은 한 번에 하나만 연다."""
    if not _one.acquire(blocking=False):
        return []
    try:
        if system_name() != "macos":
            return _tk(folder, files)
        if files:
            return _apple('set picked to choose file default location here with multiple selections allowed\nset out to ""\n'
                          "repeat with one in picked\nset out to out & POSIX path of one & linefeed\nend repeat\nreturn out", folder)
        return _apple("return POSIX path of (choose folder default location here)", folder)
    finally:
        _one.release()
