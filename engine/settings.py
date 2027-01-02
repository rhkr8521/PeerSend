"""PC에 저장하는 설정. 접속 키는 운영체제의 키 저장소에 둔다."""
from __future__ import annotations

import contextlib
import json
import locale
import os
import platform
import re
import socket
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .protocol import clean_label

PUBLIC_SERVER = os.getenv("PEERSEND_TUNNEL", "tunnel.peersend.rhkr8521.com")
_SERVICE, _KEY = "PeerSend", "tunnel_access_key"


def system_name() -> str:
    return {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), "linux")


def detect_language() -> str:
    candidates = [os.environ.get(key) for key in ("LC_ALL", "LANGUAGE", "LANG")]
    with contextlib.suppress(Exception):
        if system_name() == "macos":
            output = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=3).stdout
            candidates.insert(0, next(iter(re.findall(r'"?([A-Za-z]{2}[A-Za-z-]*)"?', output)), None))
        elif system_name() == "windows":
            import ctypes

            candidates.insert(0, locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage()))  # type: ignore[attr-defined]
    return "ko" if next((c for c in candidates if c), "").lower().startswith("ko") else "en"


def clean_server(value: str) -> str:
    """tunnel.example.com 또는 tunnel.example.com:8443"""
    host = re.sub(r"^[a-z]+://", "", value.strip().lower()).split("/")[0]
    name, _, port = host.partition(":")
    label = r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
    if len(name) > 253 or not re.fullmatch(rf"{label}(\.{label})*", name) or (port and not (port.isdigit() and 0 < int(port) < 65536)) or host.endswith(":"):
        raise ValueError("server")
    return host


def write_private(path: Path, text: str) -> None:
    """다른 사용자가 읽을 수 없게, 중간에 꺼져도 깨지지 않게 저장한다."""
    handle, temporary = tempfile.mkstemp(prefix=path.name, dir=path.parent)  # 처음부터 0600
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(temporary, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


@dataclass
class Settings:
    path: Path = field(default_factory=lambda: Path(os.getenv("PEERSEND_CONFIG") or Path.home() / ".peersend-web.json"))
    name: str = ""
    save_path: str = ""
    remote: bool = True
    server: str = ""  # 비어 있으면 공개 터널
    key: str = ""
    background: bool = True  # 창을 닫아도 계속 받기

    def load(self) -> "Settings":
        data = {}
        with contextlib.suppress(OSError, ValueError):
            data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
        self.name = clean_label(data.get("name")) or clean_label(socket.gethostname()) or "PC"
        self.save_path = str(data.get("save_path") or Path.home() / "Downloads")
        self.remote = data.get("remote") is not False
        self.background = data.get("background") is not False
        with contextlib.suppress(ValueError):
            self.server = clean_server(str(data["server"])) if data.get("server") else ""
        self.key = self._load_key() if self.server else ""
        return self

    def save(self) -> None:
        # 1.x가 남긴 Tunneler 주소와 토큰은 여기서 사라진다
        data = {"name": self.name, "save_path": self.save_path, "remote": self.remote, "server": self.server, "background": self.background}
        with contextlib.suppress(OSError):
            write_private(self.path, json.dumps(data, ensure_ascii=False, indent=2))

    @property
    def _key_file(self) -> Path:
        return self.path.with_suffix(".key")

    def _load_key(self) -> str:
        with contextlib.suppress(Exception):
            import keyring

            if value := keyring.get_password(_SERVICE, _KEY):
                return value
        with contextlib.suppress(OSError):
            return self._key_file.read_text(encoding="utf-8").strip()
        return ""

    def save_key(self, value: str) -> None:
        self.key = value
        stored = False
        with contextlib.suppress(Exception):
            import keyring

            if value:
                keyring.set_password(_SERVICE, _KEY, value)
            elif keyring.get_password(_SERVICE, _KEY):
                keyring.delete_password(_SERVICE, _KEY)
            stored = True
        with contextlib.suppress(OSError):
            if value and not stored:
                write_private(self._key_file, value)
            else:
                self._key_file.unlink(missing_ok=True)
