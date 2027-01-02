import asyncio
import json
import os
import struct
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from engine import protocol
from engine.protocol import ProtocolError, clean_filename, clean_label, parse_offer, start_receiver, start_sender


class Pipe:
    """메모리로 이어진 연결"""

    def __init__(self):
        self.reader, self.other = asyncio.StreamReader(), None
        self.change = lambda data: data

    async def read_exactly(self, size):
        try:
            return await self.reader.readexactly(size)
        except asyncio.IncompleteReadError as error:
            raise ConnectionError from error

    async def write(self, data):
        self.other.reader.feed_data(self.change(data))

    async def close(self):
        self.other.reader.feed_eof()


def pipes():
    a, b = Pipe(), Pipe()
    a.other, b.other = b, a
    return a, b


async def channels():
    return await asyncio.gather(*(start(pipe) for start, pipe in zip((start_sender, start_receiver), pipes())))


async def test_both_sides_agree():
    sender, receiver = await channels()
    assert sender.pin == receiver.pin and len(sender.pin) == 4
    await sender.send_json({"t": "offer", "name": "내 PC"})
    assert await receiver.receive_json() == {"t": "offer", "name": "내 PC"}
    data = os.urandom(protocol.CHUNK)
    await asyncio.gather(sender.send_data(data), receiver.send_json({"t": "cancel"}))
    assert await receiver.receive() == (protocol.DATA, data)
    assert (await sender.receive_json())["t"] == "cancel"


async def test_changed_repeated_or_reflected_records_are_refused():
    for attack in ("change", "repeat", "reflect", "huge", "tiny"):
        sender, receiver = await channels()
        wire = []
        sender.stream.change = lambda data: wire.append(data) or b""
        await sender.send_json({"t": "end"})
        record = wire[0]
        feed = receiver.stream.reader.feed_data
        if attack == "change":
            feed(record[:-1] + bytes([record[-1] ^ 1]))
        elif attack == "repeat":
            feed(record + record)
            await receiver.receive()
        elif attack == "reflect":
            receiver = sender
            receiver.stream.reader.feed_data(record)
        else:
            feed(struct.pack(">I", 0xFFFFFFFF if attack == "huge" else 16) + b"x" * 64)
        with pytest.raises(ProtocolError):
            await asyncio.wait_for(receiver.receive(), 2)


async def test_someone_in_the_middle_shows_different_numbers():
    same = 0
    for _ in range(40):
        (a, left), (right, b) = pipes(), pipes()
        sender, fake_receiver, fake_sender, receiver = await asyncio.gather(start_sender(a), start_receiver(left), start_sender(right), start_receiver(b))
        assert sender.pin == fake_receiver.pin and fake_sender.pin == receiver.pin
        same += sender.pin == receiver.pin
    assert same <= 1


async def test_the_sender_cannot_change_its_key_after_seeing_ours():
    a, b = pipes()
    task = asyncio.create_task(start_receiver(b))
    other = protocol.public_bytes(ec.generate_private_key(ec.SECP256R1()))
    await a.write(protocol._frame({"peersend": 2, "commit": protocol._b64(os.urandom(32))}))
    await protocol._read_hello(a)
    await a.write(protocol._frame({"key": protocol._b64(other), "nonce": protocol._b64(os.urandom(32))}))
    with pytest.raises(ProtocolError, match="commitment"):
        await task


@pytest.mark.parametrize("first", [
    b"\x00\x00\x00\x00", b"\xff\xff\xff\xff", b"\x00\x00\x10\x01" + b"a" * 4097, struct.pack(">I", 2) + b"[]", struct.pack(">I", 3) + b"\xff\xfe\xfd",
    struct.pack(">I", 2000) + b"[" * 2000, protocol._frame({"peersend": 1, "commit": ""}), protocol._frame({"peersend": 2}),
    protocol._frame({"peersend": 2, "commit": ["x"]}), protocol._frame({"peersend": 2, "commit": "AAAA"}), protocol._frame({"peersend": 2, "commit": "é" * 44}),
])
async def test_bad_first_messages(first):
    a, b = pipes()
    a.other.reader.feed_data(first)
    with pytest.raises(ProtocolError):
        await asyncio.wait_for(start_receiver(b), 2)


async def test_points_outside_the_curve_are_refused():
    key = ec.generate_private_key(ec.SECP256R1())
    for public in (b"\x04" + b"\x01" * 64, b"\x04" + b"\x00" * 64, b"\x00" * 65):
        with pytest.raises(ProtocolError):
            protocol.derive(key, public, b"")


def test_vectors():
    """Android와 iPhone도 같은 값을 확인한다."""
    v = json.loads((Path(__file__).parent / "vectors.json").read_text(encoding="utf-8"))
    sender, receiver = (ec.derive_private_key(int(v[name], 16), ec.SECP256R1()) for name in ("sender_private", "receiver_private"))
    publics = [protocol.public_bytes(key) for key in (sender, receiver)]
    assert [public.hex() for public in publics] == [v["sender_public"], v["receiver_public"]]
    assert protocol.commitment(publics[0], bytes.fromhex(v["sender_nonce"])).hex() == v["commit"]
    transcript = b"".join(struct.pack(">I", len(text)) + text.encode() for text in v["messages"])
    for key, peer in ((sender, publics[1]), (receiver, publics[0])):
        ours = protocol.derive(key, peer, transcript)
        assert (ours[0].hex(), ours[1].hex(), ours[2]) == (v["sender_key"], v["receiver_key"], v["pin"])
    for number, record in enumerate(v["sender_records"]):
        plain = bytes([record["type"]]) + bytes.fromhex(record["body"])
        sealed = AESGCM(bytes.fromhex(v["sender_key"])).encrypt(struct.pack(">IQ", 0, number), plain, None)
        assert (struct.pack(">I", len(sealed)) + sealed).hex() == record["wire"]
    for raw, clean in v["filenames"]:
        assert clean_filename(raw) == clean, raw


def test_filenames_stay_inside_the_folder():
    for raw in ("../../etc/passwd", "..\\..\\x.exe", "/abs", "C:\\Windows\\a.txt", "..", ".", "", " ", "a/..", "\x00", "a\x00b", "nul", "COM1.txt", "con .txt", "x" * 5000, "가" * 500 + ".jpg", None, 5, "a:b", "file.txt:stream", "\ud800"):
        name = clean_filename(raw)
        assert name and not set(name) & set('/\\:\x00') and name not in (".", "..") and not name.startswith(".") and len(name.encode()) <= 205, raw
    assert clean_filename("사진_exe\u202egpj.") == "사진_exegpj"  # 글자 방향을 뒤집어 확장자를 속인다
    assert clean_filename("가" * 500 + ".jpg").endswith(".jpg")
    assert clean_label("  내\n휴대폰\u200b ") == "내휴대폰"


@pytest.mark.parametrize("files", [[], None, [{}], [{"name": "a", "size": -1}], [{"name": "a", "size": 1.5}], [{"name": "a", "size": True}], [{"name": "a", "size": "1"}],
                                   ["a"], [{"name": "a", "size": 1 << 60}], [{"name": "a", "size": 1 << 50}] * 2, [{"name": "a", "size": 1}] * 1001])
def test_bad_offers(files):
    with pytest.raises(ProtocolError):
        parse_offer({"t": "offer", "files": files})
