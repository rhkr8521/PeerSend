#!/usr/bin/env python3
from __future__ import annotations

import logging
import os
import socket
import sys
import traceback
from datetime import datetime
from pathlib import Path

import uvicorn

from desktop import Desktop, autostart, find_shell
from desktop.instance import Instance
from engine.app import create_app
from engine.engine import Engine
from engine.settings import Settings

ROOT = Path(getattr(sys, "_MEIPASS", "") or Path(__file__).resolve().parent)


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
    """묶은 프로그램의 라이브러리 경로가 전해지면 창, 파일 고르기 창, 파일 관리자가 열리지 않는다."""
    if getattr(sys, "frozen", False) and sys.platform == "linux":
        os.environ.pop("LD_LIBRARY_PATH", None)
        if original := os.environ.pop("LD_LIBRARY_PATH_ORIG", None):
            os.environ["LD_LIBRARY_PATH"] = original


def main() -> None:
    _clean_environment()
    background = autostart.BACKGROUND in sys.argv[1:]
    settings = Settings()
    instance = Instance(settings.path)
    if not instance.claim():
        if not background and not instance.show_running():
            raise RuntimeError("PeerSend is already running but does not answer.")
        return

    _configure_embedded_logging()
    # 다른 기기에서 접속할 수 없도록 주소는 바꿀 수 없다. 포트는 비어 있는 것을 쓴다
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", int(os.getenv("PEERSEND_WEB_PORT", "0"))))
    port = listener.getsockname()[1]

    def stop() -> None:
        server.should_exit = True

    engine = Engine(settings.load())
    desktop = None
    if os.getenv("PEERSEND_WINDOW", "1") == "1":
        desktop = Desktop(engine, f"http://127.0.0.1:{port}", instance.key, find_shell(ROOT), stop, not background, str(ROOT / "icon.png"))
    app = create_app(port, engine, instance.key, desktop, exit_when_idle=stop)
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=3, server_header=False))
    instance.publish(port)  # 두 번째로 켠 프로그램은 답할 때까지 기다린다
    try:
        if sys.platform == "darwin" and desktop:
            from desktop.window_mac import run

            run(lambda: server.run(sockets=[listener]), stop, desktop.show_soon, _record_startup_error, instance.withdraw)
        else:
            server.run(sockets=[listener])
    finally:
        instance.withdraw()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_path = _record_startup_error()
        _notify_startup_error(log_path)
        raise SystemExit(1)
