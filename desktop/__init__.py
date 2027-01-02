"""창, 트레이 메뉴, 파일이 올 때 뜨는 작은 창.

화면은 엔진이 127.0.0.1에서 보여 주고, 여기서는 운영체제의 웹 표시 기능으로 그 화면을 띄운다.
창은 운영체제마다 따로 만든다: Windows는 Window.cs, Linux는 window_gtk.py, macOS는 window_mac.py.
셋 다 같은 지시({"do": ...})를 받고 같은 소식({"event": ...})을 보낸다.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Callable, Optional, Protocol

from engine import dialogs
from engine.engine import Engine, Failure

from . import autostart

log = logging.getLogger("peersend")
Message = dict[str, Any]
TEXT = {
    "ko": {"ready": "받을 수 있음", "busy": "파일을 주고받는 중", "open": "PeerSend 열기", "copy": "연결 코드 복사", "folder": "저장 폴더 열기",
           "autostart": "Mac을 켜면 자동으로 켜기" if sys.platform == "darwin" else "PC를 켜면 자동으로 켜기", "quit": "끝내기"},
    "en": {"ready": "Ready to receive", "busy": "Transferring", "open": "Open PeerSend", "copy": "Copy my code", "folder": "Open download folder",
           "autostart": "Open at login", "quit": "Quit"},
}


class Shell(Protocol):
    def start(self, tell: Callable[[Message], None]) -> None: ...
    def send(self, message: Message) -> None: ...
    def stop(self) -> None: ...


class Desktop:
    def __init__(self, engine: Engine, url: str, key: str, shell: Optional[Shell], quit: Callable[[], None], visible: bool = True, icon: str = "") -> None:
        self.engine, self.url, self.key, self.shell, self.quit, self.icon = engine, url, key, shell, quit, icon
        self.tray: Optional[bool] = None
        self._visible = visible  # 켤 때 창을 여는지
        self._open = self._active = self._popup = False
        self._request: Optional[str] = None
        self._menu: Any = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._task: Optional[asyncio.Task[None]] = None

    @property
    def browser(self) -> bool:
        """창을 띄울 수 없어 브라우저로 여는 중"""
        return self.shell is None

    def state(self) -> Message:
        return {"background": None if self.browser else self.engine.settings.background,
                "autostart": autostart.enabled() if autostart.available() and not self.browser else None, "tray": self.tray is not False}

    def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        if self.shell:
            self.shell.start(lambda message: self._later(self._heard, message))
            self.shell.send({"do": "start", "url": self.url, "key": self.key, "language": self.engine.language, "icon": self.icon})
        self._task = asyncio.create_task(self._watch())
        if self._visible:
            self.show()

    def stop(self) -> None:
        if self._task:
            self._task.cancel()
        if self.shell:
            self.shell.stop()

    def _later(self, call: Callable[..., None], *args: Any) -> None:
        with contextlib.suppress(RuntimeError):  # 끄는 중
            if self._loop:
                self._loop.call_soon_threadsafe(call, *args)

    def show_soon(self) -> None:
        """다른 스레드에서 부를 때"""
        self._later(self.show)

    def show(self, activation: str = "") -> None:
        if not self.shell:
            webbrowser.open(f"{self.url}/#{self.key}")
            return
        self._open = True
        self.close_popup()
        self.shell.send({"do": "open", "activation": activation})

    def popup(self, height: int) -> None:
        """작은 창의 화면이 자기 높이를 알린다. 0이면 할 일이 끝난 것이다."""
        if height <= 0:
            self.close_popup()
        elif self.shell and self._popup:
            self.shell.send({"do": "popup", "height": min(height, 600)})

    def close_popup(self) -> None:
        if self.shell and self._popup:
            self._popup = False
            self.shell.send({"do": "popup", "height": 0})
            self._quit_if_done()

    async def _watch(self) -> None:
        async with self.engine.watch() as watcher:
            while True:
                self._changed()
                await watcher.get()

    def _changed(self) -> None:
        if not self.shell:
            return
        menu = self._menu_now()
        if menu != self._menu:
            self._menu = menu
            self.shell.send({"do": "menu", **menu})
        request = self.engine.request["id"] if self.engine.request else None
        if request and request != self._request and not self._active:
            self._popup = True
            self.shell.send({"do": "popup", "height": None})  # 화면을 준비하고 높이를 알려 올 때까지 기다린다
        self._request = request
        self._quit_if_done()

    def _menu_now(self) -> Message:
        text, state = TEXT[self.engine.language], self.engine.state()
        code = state["remote"]["code"] if state["remote"]["on"] else None
        items: list[Any] = [{"id": "open", "label": text["open"]}]
        if code:
            items.append({"id": "copy", "label": text["copy"], "note": f"{code[:3]} {code[3:]}"})
        items.append({"id": "folder", "label": text["folder"]})
        if autostart.available():
            items += [None, {"id": "autostart", "label": text["autostart"], "checked": autostart.enabled()}]
        return {"status": f"{state['name']} · {text['busy' if self.engine.busy else 'ready']}", "items": [*items, None, {"id": "quit", "label": text["quit"]}]}

    def _heard(self, message: Message) -> None:
        event = message.get("event")
        if event == "menu":
            self._chosen(message.get("id"))
        elif event == "active":
            self._active = bool(message.get("on"))
        elif event == "closed":
            self._open = self._active = False
            self._quit_if_done()
        elif event == "popup_closed":
            self._popup = False
            self._quit_if_done()
        elif event == "tray":
            self.tray = bool(message.get("on"))
            self.engine.changed()
        elif event == "failed":
            log.warning("no window, using the browser: %s", message.get("reason"))
            self.shell, self.tray = None, None
            if self._open or self._request:
                self.show()
            self.engine.changed()

    def _chosen(self, item: Any) -> None:
        if item == "open":
            self.show()
        elif item == "copy" and self.shell and self.engine.tunnel and self.engine.tunnel.code:
            self.shell.send({"do": "copy", "text": self.engine.tunnel.code})
        elif item == "folder":
            threading.Thread(target=dialogs.reveal, args=(self.engine.settings.save_path,), daemon=True).start()
        elif item == "autostart":
            with contextlib.suppress(Failure):
                autostart.switch(not autostart.enabled())
            self._menu = None  # 바꾸지 못했어도 표시를 실제와 맞춘다
            self.engine.changed()
        elif item == "quit":
            self.quit()

    def _quit_if_done(self) -> None:
        if self.shell and not self._open and not self._popup and not self.engine.settings.background and not self.engine.busy:
            self.quit()


class Helper:
    """창을 맡은 프로그램 하나. 지시와 소식은 표준 입출력에 JSON 한 줄씩 쓴다. 입력이 끊기면 그 프로그램은 스스로 꺼진다."""

    def __init__(self, command: list[str], tell: Callable[[Message], None], env: Optional[dict[str, str]] = None) -> None:
        self._stopping = False
        self._writing = threading.Lock()
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL if getattr(sys, "frozen", False) else None,
                                        env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._read, args=(tell,), daemon=True).start()

    def _read(self, tell: Callable[[Message], None]) -> None:
        assert self.process.stdout
        for line in self.process.stdout:
            with contextlib.suppress(ValueError):
                if isinstance(message := json.loads(line), dict):
                    tell(message)
        code = self.process.wait()
        if not self._stopping:
            tell({"event": "failed", "reason": f"exit {code}"})

    def send(self, message: Message) -> None:
        with self._writing, contextlib.suppress(OSError, ValueError):
            assert self.process.stdin
            self.process.stdin.write(json.dumps(message, ensure_ascii=False).encode() + b"\n")
            self.process.stdin.flush()

    def stop(self) -> None:
        self._stopping = True
        with contextlib.suppress(OSError, ValueError):
            assert self.process.stdin
            self.process.stdin.close()
        try:
            self.process.wait(3)
        except subprocess.TimeoutExpired:
            self.process.kill()


class WindowsShell:
    def __init__(self, program: Path) -> None:
        self.program = program
        self._helper: Optional[Helper] = None

    def start(self, tell: Callable[[Message], None]) -> None:
        self._helper = Helper([str(self.program), "--shell"], tell)

    def send(self, message: Message) -> None:
        if self._helper:
            self._helper.send(message)

    def stop(self) -> None:
        if self._helper:
            self._helper.stop()


class LinuxShell:
    """Wayland에서는 창이 자기 자리를 정하거나, 열려 있지 않을 때 복사할 수 없다. 그래서 작은 창과 복사는 X11로 여는 두 번째 프로그램이 맡는다."""

    def __init__(self, script: Path) -> None:
        self.command = ["/usr/bin/python3", "-I", str(script)]
        self._main: Optional[Helper] = None
        self._second: Optional[Helper] = None
        self._tell: Callable[[Message], None] = lambda message: None
        self._hello: Message = {}

    def start(self, tell: Callable[[Message], None]) -> None:
        self._tell = tell
        self._main = Helper([*self.command, "main"], tell)

    def send(self, message: Message) -> None:
        if message["do"] == "start":
            self._hello = message
        if message["do"] not in ("popup", "copy"):
            if self._main:
                self._main.send(message)
            return
        if not self._second or self._second.process.poll() is not None:
            if message.get("height", "") == 0:
                return
            env = {**os.environ, **({"GDK_BACKEND": "x11"} if os.getenv("DISPLAY") else {})}
            self._second = Helper([*self.command, "popup"], self._from_second, env)
            self._second.send(self._hello)
        self._second.send(message)

    def _from_second(self, message: Message) -> None:
        # 작은 창이 죽어도 큰 창은 쓸 수 있다
        self._tell({"event": "popup_closed"} if message.get("event") == "failed" else message)

    def stop(self) -> None:
        for helper in (self._main, self._second):
            if helper:
                helper.stop()


def find_shell(folder: Path) -> Optional[Shell]:
    """이 PC에서 쓸 수 있는 창. 없으면 None이고 브라우저로 연다."""
    if sys.platform == "win32":
        program = folder / "window" / "PeerSendWindow.exe"
        return WindowsShell(program) if program.is_file() else None
    if sys.platform == "darwin":
        from .window_mac import MacShell

        return MacShell()
    if Path("/usr/bin/python3").exists() and (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        return LinuxShell(folder / "desktop" / "window_gtk.py")
    return None
