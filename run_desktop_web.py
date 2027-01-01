#!/usr/bin/env python3
from __future__ import annotations

import os
import socket
import sys
import threading
import traceback
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
import logging

import uvicorn

from engine.app import PUBLIC_UI, create_app


def _is_running(host: str, port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.35)
    try:
        return sock.connect_ex((host, port)) == 0
    finally:
        sock.close()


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


def _public_ui_available(browser_url: str, timeout: float = 2.5) -> bool:
    try:
        request = urllib.request.Request(browser_url, method="HEAD")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= int(getattr(response, "status", 200)) < 400
    except urllib.error.HTTPError as error:
        if error.code in (401, 403, 405):
            return True
    except Exception:
        pass
    try:
        request = urllib.request.Request(browser_url, method="GET")
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= int(getattr(response, "status", 200)) < 400
    except Exception:
        return False


def main() -> None:
    port = int(os.getenv("PEERSEND_WEB_PORT", "8765"))
    local_ui = f"http://127.0.0.1:{port}"
    from_browser = any(arg.startswith("peersend://") for arg in sys.argv[1:])
    open_browser = os.getenv("PEERSEND_OPEN_BROWSER", "1") == "1" and not from_browser

    def show() -> None:
        # 인터넷이 없어도 쓸 수 있게 프로그램에 든 화면을 연다
        public = os.getenv("PEERSEND_UI_URL", PUBLIC_UI)
        webbrowser.open(public if _public_ui_available(public) else local_ui)

    if _is_running("127.0.0.1", port):
        if open_browser:
            show()
        return

    _configure_embedded_logging()
    stop: list[uvicorn.Server] = []
    app = create_app(port, exit_when_idle=lambda: setattr(stop[0], "should_exit", True))
    # 다른 기기에서 접속할 수 없도록 주소는 바꿀 수 없다
    stop.append(uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None, access_log=False, timeout_graceful_shutdown=3, server_header=False)))
    if open_browser:
        timer = threading.Timer(1.0, show)
        timer.daemon = True
        timer.start()
    stop[0].run()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_path = _record_startup_error()
        _notify_startup_error(log_path)
        raise SystemExit(1)
