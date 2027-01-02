"""PC를 켜면 자동으로 켜기. 설치한 프로그램에서만 쓸 수 있고, 지금 사용자에게만 적용한다."""
from __future__ import annotations

import os
import plistlib
import sys
from pathlib import Path

from engine.engine import Failure

BACKGROUND = "--background"
_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
_LABEL = "com.rhkr8521.peersend.login"


def available() -> bool:
    return bool(getattr(sys, "frozen", False))


def _linux_file() -> Path:
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "peersend.desktop"


def _mac_file() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{_LABEL}.plist"


def enabled() -> bool:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN) as key:
                return bool(winreg.QueryValueEx(key, "PeerSend")[0])
        except OSError:
            return False
    return (_mac_file() if sys.platform == "darwin" else _linux_file()).is_file()


def switch(on: bool) -> None:
    try:
        if sys.platform == "win32":
            _switch_windows(on)
        elif sys.platform == "darwin":
            _write(_mac_file(), _mac_entry() if on else None)
        else:
            _write(_linux_file(), _linux_entry() if on else None)
    except OSError:
        raise Failure("autostart") from None


def _switch_windows(on: bool) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN) as key:
        if on:
            winreg.SetValueEx(key, "PeerSend", 0, winreg.REG_SZ, f'"{sys.executable}" {BACKGROUND}')
        elif enabled():
            winreg.DeleteValue(key, "PeerSend")


def _write(path: Path, content: bytes | None) -> None:
    if content is None:
        path.unlink(missing_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def _linux_entry() -> bytes:
    # TryExec: 프로그램을 지우면 이 파일이 남아 있어도 무시된다
    return f"[Desktop Entry]\nType=Application\nName=PeerSend\nIcon=peersend\nTryExec=/usr/bin/peersend\nExec=/usr/bin/peersend {BACKGROUND}\nTerminal=false\n".encode()


def _mac_entry() -> bytes:
    app = next((parent for parent in Path(sys.executable).parents if parent.suffix == ".app"), None)
    # 내려받은 자리에서 바로 켜면 macOS가 잠시 쓰는 곳에서 실행하므로 다음에는 그 경로가 없다
    if not app or "AppTranslocation" in app.parts or str(app).startswith("/Volumes/"):
        raise Failure("move_app")
    return plistlib.dumps({"Label": _LABEL, "ProgramArguments": ["/usr/bin/open", "-g", str(app), "--args", BACKGROUND], "RunAtLoad": True})
