#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional
import logging

import uvicorn

from engine.app import create_app

RECONNECT = "peersend://reconnect"


def _running(port: int) -> Optional[bool]:
    """PeerSend가 켜져 있으면 True, 다른 프로그램이 쓰고 있으면 False, 비어 있으면 None"""
    try:
        # 프록시 설정이 있어도 이 PC에 직접 묻는다
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/api/health", timeout=2) as reply:
            return json.loads(reply.read(1000)).get("product") == "PeerSend Engine"
    except urllib.error.HTTPError:
        return False
    except (OSError, ValueError, AttributeError):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.5)
            return False if probe.connect_ex(("127.0.0.1", port)) == 0 else None


def _startup_log_path() -> Path:
    if sys.platform.startswith("win"):
        base_dir = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        log_dir = base_dir / "PeerSend" / "logs"
    else:
        log_dir = Path.home() / ".peersend" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / "startup-error.log"


def _record_startup_error() -> Path:
    log_path = _startup_log_path()
    timestamp = datetime.now().isoformat(timespec="seconds")
    payload = f"[{timestamp}] PeerSend startup failed\n{traceback.format_exc()}\n"
    log_path.write_text(payload, encoding="utf-8")
    return log_path


def _notify_startup_error(log_path: Path) -> None:
    message = f"PeerSend failed to start.\n\nSee the log for details:\n{log_path}"
    if getattr(sys, "frozen", False) and sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, "PeerSend", 0x10)
            return
        except Exception:
            pass
    print(message, file=sys.stderr)


def _configure_embedded_logging() -> None:
    if getattr(sys, "frozen", False):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def _clean_environment() -> None:
    """묶은 프로그램의 라이브러리 경로가 전해지면 브라우저, 파일 고르기 창, 파일 관리자가 열리지 않는다."""
    if getattr(sys, "frozen", False) and sys.platform == "linux":
        os.environ.pop("LD_LIBRARY_PATH", None)
        if original := os.environ.pop("LD_LIBRARY_PATH_ORIG", None):
            os.environ["LD_LIBRARY_PATH"] = original


def _serve_on_mac(server: uvicorn.Server, show: Callable[[], None]) -> None:
    """macOS는 켜져 있는 프로그램을 다시 누르면 새로 실행하지 않고 신호만 보낸다. 그 신호를 받아 화면을 연다."""
    from AppKit import NSApplication, NSObject  # type: ignore[import-not-found]
    from PyObjCTools import AppHelper  # type: ignore[import-not-found]

    class Delegate(NSObject):  # type: ignore[misc]
        def applicationShouldHandleReopen_hasVisibleWindows_(self, _app, _visible):  # noqa: N802
            show()
            return False

        def application_openURLs_(self, _app, urls):  # noqa: N802
            if not all(str(url.absoluteString()).startswith(RECONNECT) for url in urls):
                show()

        def applicationShouldTerminate_(self, _app):  # noqa: N802
            server.should_exit = True
            return 2  # NSTerminateLater: 엔진이 정리를 마치면 아래에서 끝낸다

    def serve() -> None:
        code = 1
        try:
            server.run()
            code = 0
        except BaseException:
            _record_startup_error()
        os._exit(code)

    delegate = Delegate.alloc().init()
    NSApplication.sharedApplication().setDelegate_(delegate)
    threading.Thread(target=serve, daemon=True).start()
    AppHelper.runEventLoop()


def main() -> None:
    _clean_environment()
    port = int(os.getenv("PEERSEND_WEB_PORT", "8765"))
    # 열려 있던 화면이 다시 켜 달라고 한 것이면 그 화면이 스스로 연결한다
    reconnect = any(arg.startswith(RECONNECT) for arg in sys.argv[1:])
    open_browser = os.getenv("PEERSEND_OPEN_BROWSER", "1") == "1" and not reconnect

    def show() -> None:
        webbrowser.open(f"http://127.0.0.1:{port}")

    running = _running(port)
    if running is False:
        raise RuntimeError(f"Another program is using port {port}.")
    if running:
        if open_browser:
            show()
        return

    _configure_embedded_logging()
    app = create_app(port, exit_when_idle=lambda: setattr(server, "should_exit", True))
    # 다른 기기에서 접속할 수 없도록 주소는 바꿀 수 없다
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None, access_log=False, timeout_graceful_shutdown=3, server_header=False))

    def show_when_ready() -> None:
        for _ in range(300):
            if server.started:
                show()
                return
            time.sleep(0.1)

    if open_browser:
        threading.Thread(target=show_when_ready, daemon=True).start()
    if sys.platform == "darwin" and getattr(sys, "frozen", False):
        _serve_on_mac(server, show)
    else:
        server.run()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_path = _record_startup_error()
        _notify_startup_error(log_path)
        raise SystemExit(1)
