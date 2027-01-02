"""PeerSend 통신 방식 v2 (docs/protocol.md). 상대가 보낸 값은 모두 믿지 않는다."""
from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import hmac
import json
import os
import struct
import unicodedata
from typing import Any, Optional, Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VERSION = 2
MAX_HELLO = 4096
MAX_PLAIN = 1024 * 1024
CHUNK = 256 * 1024
MAX_FILES = 1000
MAX_SIZE = 1 << 50
JSON, DATA = 1, 2
SYSTEMS = ("windows", "macos", "linux", "android", "ios", "ipados")
DECLINES = ("declined", "busy", "space", "timeout")


class ProtocolError(Exception):
    """상대가 규칙을 어겼다. 연결을 끊는다."""


class Stream(Protocol):
    async def read_exactly(self, size: int) -> bytes: ...
    async def write(self, data: bytes) -> None: ...
    async def close(self) -> None: ...


class TcpStream:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._reader, self._writer = reader, writer

    async def read_exactly(self, size: int) -> bytes:
        try:
            return await self._reader.readexactly(size)
        except (asyncio.IncompleteReadError, OSError) as error:
            raise ConnectionError("connection closed") from error

    async def write(self, data: bytes) -> None:
        self._writer.write(data)
        await self._writer.drain()

    async def close(self) -> None:
        self._writer.close()
        try:
            await asyncio.wait_for(self._writer.wait_closed(), 2)
        except (OSError, asyncio.TimeoutError):
            self._writer.transport.abort()


# ===== 암호화 시작 =====
def _frame(message: dict[str, Any]) -> bytes:
    body = json.dumps(message, separators=(",", ":")).encode()
    return struct.pack(">I", len(body)) + body


async def _read_hello(stream: Stream) -> tuple[bytes, dict[str, Any]]:
    head = await stream.read_exactly(4)
    size = struct.unpack(">I", head)[0]
    if not 0 < size <= MAX_HELLO:
        raise ProtocolError("bad hello size")
    body = await stream.read_exactly(size)
    return head + body, parse_json(body)


def parse_json(body: bytes) -> dict[str, Any]:
    try:
        message = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise ProtocolError("bad json") from error
    if not isinstance(message, dict):
        raise ProtocolError("bad json")
    return message


def _bytes_field(message: dict[str, Any], name: str, size: int) -> bytes:
    try:
        value = base64.b64decode(message.get(name) or "", validate=True)
    except (TypeError, ValueError, binascii.Error) as error:
        raise ProtocolError(f"bad {name}") from error
    if len(value) != size:
        raise ProtocolError(f"bad {name}")
    return value


def _b64(value: bytes) -> str:
    return base64.b64encode(value).decode()


def commitment(public: bytes, nonce: bytes) -> bytes:
    return hashlib.sha256(b"PeerSend v2 commit" + public + nonce).digest()


def public_bytes(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def derive(key: ec.EllipticCurvePrivateKey, peer_public: bytes, transcript: bytes) -> tuple[bytes, bytes, str]:
    """(보내는 쪽 키, 받는 쪽 키, 확인 번호)"""
    try:
        peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), peer_public)
    except ValueError as error:
        raise ProtocolError("bad key") from error
    secret = key.exchange(ec.ECDH(), peer)
    salt = hashlib.sha256(transcript).digest()

    def expand(info: bytes, size: int) -> bytes:
        return HKDF(hashes.SHA256(), size, salt, info).derive(secret)

    pin = struct.unpack(">I", expand(b"PeerSend v2 pin", 4))[0] % 10000
    return expand(b"PeerSend v2 sender", 32), expand(b"PeerSend v2 receiver", 32), f"{pin:04d}"


class SecureChannel:
    def __init__(self, stream: Stream, send_key: bytes, receive_key: bytes, pin: str) -> None:
        self.stream, self.pin = stream, pin
        self._seal, self._open = AESGCM(send_key), AESGCM(receive_key)
        self._sent = self._received = 0
        self._write_lock = asyncio.Lock()  # 파일을 보내는 중에도 취소를 보낼 수 있다

    async def _send(self, kind: int, body: bytes) -> None:
        async with self._write_lock:
            nonce = struct.pack(">IQ", 0, self._sent)
            plain = bytes([kind]) + body
            sealed = self._seal.encrypt(nonce, plain, None) if len(plain) < 4096 else await asyncio.to_thread(self._seal.encrypt, nonce, plain, None)
            self._sent += 1  # 암호화하다 취소되면 보낸 것이 없으므로 번호도 그대로 둔다
            await self.stream.write(struct.pack(">I", len(sealed)) + sealed)

    async def send_json(self, message: dict[str, Any]) -> None:
        body = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode()
        if len(body) >= MAX_PLAIN:
            raise ValueError("message too large")
        await self._send(JSON, body)

    async def send_data(self, body: bytes) -> None:
        await self._send(DATA, body)

    async def receive(self) -> tuple[int, bytes]:
        size = struct.unpack(">I", await self.stream.read_exactly(4))[0]
        if not 17 <= size <= MAX_PLAIN + 16:
            raise ProtocolError("bad record size")
        sealed = await self.stream.read_exactly(size)
        nonce = struct.pack(">IQ", 0, self._received)
        self._received += 1
        try:
            plain = self._open.decrypt(nonce, sealed, None) if size < 4096 else await asyncio.to_thread(self._open.decrypt, nonce, sealed, None)
        except InvalidTag as error:
            raise ProtocolError("bad record") from error
        if plain[0] not in (JSON, DATA):
            raise ProtocolError("bad record type")
        return plain[0], plain[1:]

    async def receive_json(self) -> dict[str, Any]:
        kind, body = await self.receive()
        if kind != JSON:
            raise ProtocolError("unexpected data")
        return parse_json(body)

    async def close(self) -> None:
        await self.stream.close()


async def start_sender(stream: Stream) -> SecureChannel:
    key, nonce = ec.generate_private_key(ec.SECP256R1()), os.urandom(32)
    public = public_bytes(key)
    first = _frame({"peersend": VERSION, "commit": _b64(commitment(public, nonce))})
    await stream.write(first)
    second, reply = await _read_hello(stream)
    if reply.get("peersend") != VERSION:
        raise ProtocolError("different version")
    peer, _ = _bytes_field(reply, "key", 65), _bytes_field(reply, "nonce", 32)
    third = _frame({"key": _b64(public), "nonce": _b64(nonce)})
    mine, theirs, pin = derive(key, peer, first + second + third)
    await stream.write(third)
    return SecureChannel(stream, mine, theirs, pin)


async def start_receiver(stream: Stream) -> SecureChannel:
    first, hello = await _read_hello(stream)
    if hello.get("peersend") != VERSION:
        raise ProtocolError("different version")
    commit = _bytes_field(hello, "commit", 32)
    key = ec.generate_private_key(ec.SECP256R1())
    second = _frame({"peersend": VERSION, "key": _b64(public_bytes(key)), "nonce": _b64(os.urandom(32))})
    await stream.write(second)
    third, reveal = await _read_hello(stream)
    peer, nonce = _bytes_field(reveal, "key", 65), _bytes_field(reveal, "nonce", 32)
    if not hmac.compare_digest(commitment(peer, nonce), commit):
        raise ProtocolError("bad commitment")
    theirs, mine, pin = derive(key, peer, first + second + third)
    return SecureChannel(stream, mine, theirs, pin)


# ===== 보낼 파일 목록 =====
def clean_label(value: Any, limit: int = 60) -> str:
    """화면에 보여 줄 이름. 제어 문자와 글자 방향을 바꾸는 문자를 없앤다."""
    text = "".join(c for c in str(value or "")[:1000] if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Zl", "Zp"))
    return text.strip().encode("utf-8")[:limit].decode("utf-8", "ignore").strip()


_RESERVED = {"con", "prn", "aux", "nul", *(f"com{n}" for n in range(1, 10)), *(f"lpt{n}" for n in range(1, 10))}


def clean_filename(value: Any) -> str:
    """어느 운영체제에서도 저장 폴더를 벗어나지 않는 파일 이름"""
    name = unicodedata.normalize("NFC", clean_label(str(value or "")[-1000:].replace("\\", "/").rsplit("/", 1)[-1], 4000))
    name = "".join("_" if c in '<>:"|?*' else c for c in name).strip(" .")
    stem, dot, suffix = name.rpartition(".")
    if not dot or len(suffix.encode()) > 20:
        stem, suffix = name, ""
    stem = stem.encode("utf-8")[:180].decode("utf-8", "ignore").rstrip(" .") or "file"
    if stem.split(".")[0].strip().lower() in _RESERVED:
        stem = "_" + stem
    return f"{stem}.{suffix}" if suffix else stem


def known_system(value: Any) -> str:
    return value if isinstance(value, str) and value in SYSTEMS else ""


def parse_offer(message: dict[str, Any]) -> dict[str, Any]:
    files = message.get("files")
    if message.get("t") != "offer" or not isinstance(files, list) or not 0 < len(files) <= MAX_FILES:
        raise ProtocolError("bad offer")
    clean = []
    for item in files:
        size = item.get("size") if isinstance(item, dict) else None
        if type(size) is not int or not 0 <= size <= MAX_SIZE:
            raise ProtocolError("bad file size")
        clean.append({"name": clean_filename(item.get("name")), "size": size})
    total = sum(item["size"] for item in clean)
    if total > MAX_SIZE:
        raise ProtocolError("bad file size")
    return {"name": clean_label(message.get("name")) or "?", "os": known_system(message.get("os")), "files": clean, "total": total}


def decline_reason(message: dict[str, Any]) -> Optional[str]:
    reason = message.get("reason")
    return reason if reason in DECLINES else "declined"
