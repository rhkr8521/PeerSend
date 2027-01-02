"""실제 창을 띄워 여닫고, 파일이 올 때 뜨는 작은 창의 버튼을 마우스로 눌러 본다: python tests/window.py 사진을_남길_폴더

화면이 있는 PC(CI)에서만 쓴다. Linux는 Xvfb와 창 관리자, xdotool이 필요하다.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
WORK = Path(tempfile.mkdtemp())
os.environ.update(PEERSEND_CONFIG=str(WORK / "s.json"), PEERSEND_TUNNEL="127.0.0.1:1", PEERSEND_VERSION_URL="http://127.0.0.1:1/")
sys.argv = ["peersend"]

import peersend  # noqa: E402
from engine.engine import Engine  # noqa: E402

result = ["did not finish"]
desktops: list["Desktop"] = []


class Desktop(peersend.Desktop):
    def __init__(self, *values) -> None:
        super().__init__(*values)
        self.heights: list[object] = []
        desktops.append(self)

    def popup(self, height: int) -> None:
        self.heights.append(height)
        super().popup(height)


def take(name: str) -> None:
    path = OUT / f"{name}.png"
    if sys.platform == "darwin":
        subprocess.run(["screencapture", "-x", str(path)], check=False)
    elif sys.platform == "win32":
        from PIL import ImageGrab

        ImageGrab.grab().save(path)
    else:
        subprocess.run(["import", "-window", "root", str(path)], check=True)


def close_window() -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.PostMessageW(ctypes.windll.user32.FindWindowW(None, "PeerSend"), 0x10, 0, 0)
    elif sys.platform == "darwin":
        from PyObjCTools import AppHelper

        AppHelper.callAfter(lambda: desktops[0].shell.window.performClose_(None))
    else:
        subprocess.run(["xdotool", "key", "alt+F4"], check=True)


def quiet() -> bool:
    """작은 창이 떠도 쓰던 창이 그대로 키보드를 쓴다"""
    if sys.platform == "win32":
        import ctypes

        title = ctypes.create_unicode_buffer(100)
        ctypes.windll.user32.GetWindowTextW(ctypes.windll.user32.GetForegroundWindow(), title, 100)
        return title.value != "PeerSend"
    if sys.platform == "darwin":
        from AppKit import NSWorkspace

        return NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier() != os.getpid()
    return subprocess.run(["xdotool", "getwindowfocus", "getwindowname"], capture_output=True, text=True, check=False).stdout.strip() != "PeerSend"


def click_popup(from_right: int, from_bottom: int) -> None:
    """작은 창의 오른쪽 아래 모서리에서 잰 자리를 누른다"""
    right, bottom = 16 + from_right, 16 + from_bottom
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        area = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
        user32.SetCursorPos(area.right - right, area.bottom - bottom)
        user32.mouse_event(2, 0, 0, 0, 0)
        user32.mouse_event(4, 0, 0, 0, 0)
    elif sys.platform == "darwin":
        import Quartz
        from AppKit import NSScreen

        screen = NSScreen.screens()[0]
        area, height = screen.visibleFrame(), screen.frame().size.height
        place = (area.origin.x + area.size.width - right, height - area.origin.y - bottom)
        for kind in (Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateMouseEvent(None, kind, place, Quartz.kCGMouseButtonLeft))
    else:
        width, height = map(int, subprocess.run(["xdotool", "getdisplaygeometry"], capture_output=True, text=True, check=True).stdout.split())
        subprocess.run(["xdotool", "mousemove", str(width - right), str(height - bottom), "click", "1"], check=True)


class TestEngine(Engine):
    answers: list[bool] = []

    async def start(self) -> None:
        self.settings.name, self.settings.remote, self.settings.save_path = "PC", False, str(WORK)
        await super().start()
        self._scenario = asyncio.create_task(self.play())

    def answer(self, identifier: str, accept: bool) -> None:
        self.answers.append(accept)
        self.request = None
        if accept:
            self.transfer = {"direction": "receive", "peer": "아이패드", "os": "ipados", "phase": "moving", "total": 100, "done": 60, "speed": 11800000, "remaining": 2, "file": "발표자료.key", "index": 1, "count": 3, "pin": "1819"}
        self.changed()

    async def until(self, what: str, check, limit: float = 30) -> None:
        for _ in range(int(limit * 10)):
            if check():
                print("ok", what, flush=True)
                return
            await asyncio.sleep(0.1)
        await asyncio.to_thread(take, "failed")
        raise AssertionError(f"{what}: heights={desktops[0].heights} {desktops[0].state()} {vars(desktops[0])}")

    def offer(self, identifier: str) -> None:
        self.request = {"id": identifier, "name": "아이패드", "os": "ipados", "pin": "1819", "count": 3, "total": 43100000, "files": [{"name": "발표자료.key"}]}
        self.changed()

    async def play(self) -> None:
        try:
            while not desktops:
                await asyncio.sleep(0.1)
            desktop = desktops[0]
            watching = lambda: len(self._watchers) - 1  # 하나는 Desktop 자신  # noqa: E731
            await self.until("the window opens", lambda: watching() == 1 and not desktop.browser)
            await asyncio.sleep(2)
            await asyncio.to_thread(take, "1-window")
            await asyncio.to_thread(close_window)
            await self.until("the window closes", lambda: not desktop._open and watching() == 0)

            self.offer("one")
            await self.until("a small window opens", lambda: desktop.heights and desktop.heights[-1] > 150)
            await asyncio.sleep(1.5)
            await asyncio.to_thread(take, "2-request")
            await self.until("the keyboard stays where it was", quiet, 3)
            await asyncio.to_thread(click_popup, 55, 42)
            await self.until("accepting with the mouse", lambda: self.answers == [True], 10)
            await asyncio.sleep(1)
            await asyncio.to_thread(take, "3-moving")
            self.transfer = None
            self._publish({"type": "finished", "direction": "receive", "peer": "아이패드", "error": "", "count": 3})
            self.changed()
            await asyncio.sleep(1)
            await asyncio.to_thread(take, "4-received")
            await asyncio.to_thread(click_popup, 30, 36)
            await self.until("closing the result", lambda: desktop.heights[-1] == 0 and watching() == 0, 10)

            self.offer("two")
            await self.until("another request opens it again", lambda: desktop.heights[-1] > 150)
            await asyncio.sleep(1)
            desktop.show()
            await self.until("the window opens again in its place", lambda: desktop._open and not desktop._popup and watching() == 1)
            await asyncio.sleep(2)
            await asyncio.to_thread(take, "5-window-again")
            result[:] = []
        except BaseException as error:
            result[:] = [repr(error)]
        desktops[0].quit()


peersend.Engine, peersend.Desktop = TestEngine, Desktop
if sys.platform == "win32":  # 묶기 전에는 dist에 있다
    find = peersend.find_shell
    peersend.find_shell = lambda folder: find(ROOT / "dist")
elif sys.platform == "darwin":
    leave = os._exit
    os._exit = lambda code: (print("failed: " + result[0] if result else "ok all", flush=True), leave(1 if result else code))
peersend.main()
print("failed: " + result[0] if result else "ok all", flush=True)
raise SystemExit(1 if result else 0)
