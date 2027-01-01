import asyncio
import hashlib
import os
import struct

import pytest

from conftest import until
from engine import engine as engine_module
from engine.engine import Failure
from engine.protocol import TcpStream, start_sender


def write(folder, files):
    folder.mkdir(exist_ok=True)
    for name, size in files.items():
        (folder / name).write_bytes(os.urandom(size))
    return [str(folder / name) for name in files]


def digests(folder):
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}


async def dial(engine):
    return TcpStream(*await asyncio.open_connection("127.0.0.1", engine.listening))


async def offer(engine, files=({"name": "a.txt", "size": 5},)):
    channel = await start_sender(await dial(engine))
    await channel.send_json({"t": "offer", "name": "손님", "os": "ios", "files": list(files)})
    return channel


async def test_sends_files(make, tmp_path):
    pc, phone = await make("PC"), await make("휴대폰")
    pc.add_paths(write(tmp_path / "src", {"큰 파일.bin": 5_000_001, "빈 파일": 0, "a.txt": 10}))
    pc.send(peer="휴대폰")
    request = await until(lambda: phone.request)
    assert (request["name"], request["count"], request["total"], request["remote"]) == ("PC", 3, 5_000_011, False)
    await until(lambda: pc.transfer["phase"] == "waiting")
    assert pc.transfer["pin"] == request["pin"]
    assert not list((tmp_path / "휴대폰").iterdir())  # 누르기 전에는 아무것도 만들지 않는다
    phone.answer(request["id"], True)
    await until(lambda: pc.log and phone.log)
    assert [event["error"] for event in pc.log + phone.log] == ["", ""]
    assert digests(tmp_path / "src") == digests(tmp_path / "휴대폰")
    assert not pc.files and not pc.busy and not phone.busy


async def test_keeps_existing_files(make, tmp_path):
    pc, phone = await make("PC"), await make("phone")
    (tmp_path / "phone" / "a.txt").write_text("mine")
    for _ in range(2):
        pc.add_paths(write(tmp_path / "src", {"a.txt": 10}))
        pc.send(peer="phone")
        phone.answer((await until(lambda: phone.request))["id"], True)
        await until(lambda: not pc.busy and not phone.busy)
    assert sorted(digests(tmp_path / "phone")) == ["a (1).txt", "a (2).txt", "a.txt"]
    assert (tmp_path / "phone" / "a.txt").read_text() == "mine"


async def test_decline_busy_timeout_and_no_space(make, tmp_path, monkeypatch):
    pc, phone = await make("PC"), await make("phone")
    pc.add_paths(write(tmp_path / "src", {"a.txt": 10}))

    async def result():
        await until(lambda: pc.log)
        return pc.log.pop()["error"]

    pc.send(peer="phone")
    request = await until(lambda: phone.request)
    other = await offer(phone)
    assert await other.receive_json() == {"t": "decline", "reason": "busy"}
    with pytest.raises(Failure):
        phone.answer("다른 요청", True)
    phone.answer(request["id"], False)
    assert await result() == "declined"
    monkeypatch.setattr(engine_module, "ANSWER_TIMEOUT", 0.2)
    pc.send(peer="phone")
    assert await result() == "timeout"
    monkeypatch.setattr(engine_module, "ANSWER_TIMEOUT", 10)
    monkeypatch.setattr(engine_module, "SPARE_DISK", 1 << 60)
    pc.send(peer="phone")
    phone.answer((await until(lambda: phone.request))["id"], True)
    assert await result() == "space"
    assert len(pc.files) == 1 and not list((tmp_path / "phone").iterdir())


@pytest.mark.parametrize("who", ["sender", "receiver"])
@pytest.mark.parametrize("when", ["waiting", "moving"])
async def test_cancel(make, tmp_path, who, when):
    pc, phone = await make("PC"), await make("phone")
    pc.add_paths(write(tmp_path / "src", {"first": 10, "big": 300_000_000 if when == "moving" else 10}))
    pc.send(peer="phone")
    request = await until(lambda: phone.request)
    if when == "moving":
        phone.answer(request["id"], True)
        await until(lambda: phone.transfer and phone.transfer["done"] > 1_000_000)
        (pc if who == "sender" else phone).cancel()
    elif who == "sender":
        pc.cancel()
    else:
        phone.answer(request["id"], False)
    await until(lambda: not pc.busy and not phone.busy and pc.log)
    mine, theirs = (pc, phone) if who == "sender" else (phone, pc)
    if when == "moving" or who == "sender":
        await until(lambda: theirs.log)
        assert theirs.log[-1]["error"] == "cancelled_by_peer"
        assert mine.log[-1]["error"] == "cancelled"
    await until(lambda: [path.name for path in (tmp_path / "phone").iterdir()] == (["first"] if when == "moving" else []))  # 조각은 남지 않는다


async def test_cancel_reaches_a_sender_that_is_still_sending(make):
    phone = await make("phone")
    channel = await offer(phone, [{"name": "big", "size": 1 << 30}])
    phone.answer((await until(lambda: phone.request))["id"], True)
    assert (await channel.receive_json())["t"] == "accept"
    await channel.send_data(bytes(1 << 18))
    await until(lambda: phone.transfer["done"])
    phone.cancel()
    for _ in range(80):  # 취소를 읽기 전까지는 계속 보낼 수 있어야 한다
        await channel.send_data(bytes(1 << 18))
    assert await channel.receive_json() == {"t": "cancel"}
    await channel.close()
    await until(lambda: not phone.busy)


async def test_connection_lost(make, tmp_path):
    phone = await make("phone")
    channel = await offer(phone, [{"name": "a", "size": 1000}])
    phone.answer((await until(lambda: phone.request))["id"], True)
    assert (await channel.receive_json())["t"] == "accept"
    await channel.send_data(b"x" * 500)
    await until(lambda: phone.transfer["done"] == 500)
    await channel.close()
    await until(lambda: phone.log)
    assert phone.log[0]["error"] == "lost" and not list((tmp_path / "phone").iterdir())


async def test_file_disappears_before_sending(make, tmp_path):
    pc, phone = await make("PC"), await make("phone")
    pc.add_paths(write(tmp_path / "src", {"a": 10}))
    (tmp_path / "src" / "a").unlink()
    pc.send(peer="phone")
    await until(lambda: pc.log)
    assert pc.log[0]["error"] == "file" and not phone.request


# ===== 규칙을 지키지 않는 상대 =====
@pytest.mark.parametrize("body", [b"", b"{}", b"\x80\x04." + bytes(200), b"GET / HTTP/1.1\r\n\r\n"])
async def test_garbage_is_refused(make, tmp_path, body):
    phone = await make("phone")
    stream = await dial(phone)
    await stream.write(struct.pack(">I", len(body)) + body)
    with pytest.raises(ConnectionError):
        await asyncio.wait_for(stream.read_exactly(1), 3)
    assert not phone.request and not list((tmp_path / "phone").iterdir())


@pytest.mark.parametrize("early", ["data", "start", "end"])
async def test_nothing_is_saved_without_approval(make, tmp_path, early):
    phone = await make("phone")
    channel = await offer(phone)
    await until(lambda: phone.request)
    if early == "data":
        await channel.send_data(b"hello")
    else:
        await channel.send_json({"t": "START_TRANSFER" if early == "start" else "end"})
    with pytest.raises(ConnectionError):
        await asyncio.wait_for(channel.receive(), 3)
    await until(lambda: not phone.busy)
    assert not list((tmp_path / "phone").iterdir())


async def test_data_without_an_offer(make, tmp_path):
    phone = await make("phone")
    channel = await start_sender(await dial(phone))
    await channel.send_data(b"hello")
    with pytest.raises(ConnectionError):
        await asyncio.wait_for(channel.receive(), 3)
    assert not phone.request and not list((tmp_path / "phone").iterdir())


@pytest.mark.parametrize("sent", [[b"x" * 6], [b"hello", b"x"], [b""]])
async def test_more_data_than_promised(make, tmp_path, sent):
    phone = await make("phone")
    channel = await offer(phone)
    phone.answer((await until(lambda: phone.request))["id"], True)
    assert (await channel.receive_json())["t"] == "accept"
    for body in sent:
        await channel.send_data(body)
    with pytest.raises(ConnectionError):
        await asyncio.wait_for(channel.receive(), 3)
    await until(lambda: not phone.busy)
    assert all(path.stat().st_size <= 5 for path in (tmp_path / "phone").iterdir())


async def test_names_cannot_leave_the_folder(make, tmp_path):
    phone = await make("phone")
    names = ["../escape", "/etc/escape", "..\\escape", "escape\x00.txt"]
    channel = await offer(phone, [{"name": name, "size": 1} for name in names])
    phone.answer((await until(lambda: phone.request))["id"], True)
    await channel.receive_json()
    for _ in names:
        await channel.send_data(b"x")
    await channel.send_json({"t": "end"})
    assert (await channel.receive_json())["t"] == "saved"
    assert sorted(path.name for path in (tmp_path / "phone").iterdir()) == ["escape", "escape (1)", "escape (2)", "escape.txt"]
    assert not (tmp_path / "escape").exists()


async def test_silent_connections_are_limited(make, monkeypatch):
    monkeypatch.setattr(engine_module, "HELLO_TIMEOUT", 0.5)
    phone = await make("phone")
    silent = [await dial(phone) for _ in range(30)]
    await asyncio.sleep(0.1)
    assert phone._strangers.total() == engine_module.MAX_STRANGERS_PER_ADDRESS
    await until(lambda: not phone._strangers and not phone._tasks)
    channel = await offer(phone)
    await until(lambda: phone.request)
    await channel.close()
    for stream in silent:
        await stream.close()


async def test_old_settings_lose_the_shared_token(tmp_path):
    from engine.settings import Settings

    path = tmp_path / "old.json"
    path.write_text('{"save_path": "/x", "tunnel_token": "secret", "custom_tunnel_host": "old.example.com"}')
    settings = Settings(path=path).load()
    assert settings.save_path == "/x" and settings.server == "" and settings.remote
    settings.save()
    assert "secret" not in path.read_text()
    assert os.name == "nt" or path.stat().st_mode & 0o77 == 0  # Windows는 사용자 폴더의 권한을 따른다


# ===== 터널 =====
async def test_remote_transfer(make, relay, tmp_path):
    server, _ = relay()
    pc, phone = await make("PC", remote=True, server=server), await make("phone", remote=True, server=server)
    code = await until(lambda: phone.state()["remote"]["code"])
    pc.add_paths(write(tmp_path / "src", {"big": 30_000_000, "small": 3}))
    with pytest.raises(Failure, match="own_code"):
        pc.send(code=await until(lambda: pc.state()["remote"]["code"]))
    pc.send(code=f"{code[:3]} {code[3:]}")
    request = await until(lambda: phone.request)
    assert request["remote"] and request["address"] == ""
    await until(lambda: pc.transfer["pin"] == request["pin"])
    phone.answer(request["id"], True)
    await until(lambda: pc.log and phone.log, 30)
    assert [event["error"] for event in pc.log + phone.log] == ["", ""]
    assert digests(tmp_path / "src") == digests(tmp_path / "phone")
    assert pc.log[0]["peer"] == "phone"  # 코드로 연결해도 끝나면 이름을 안다


async def test_remote_errors_and_reconnect(make, relay, tmp_path):
    server, process = relay(key="private")
    pc = await make("PC", remote=True, server=server, key="wrong")
    await until(lambda: pc.state()["remote"]["error"] == "denied")
    await pc.set_remote(True, server, "private")
    await until(lambda: pc.state()["remote"]["status"] == "ready")
    pc.add_paths(write(tmp_path / "src", {"a": 3}))
    pc.send(code="000000" if pc.tunnel.code != "000000" else "000001")
    await until(lambda: pc.log)
    assert pc.log[0]["error"] == "not_found"
    process.kill()
    process.wait()
    await until(lambda: pc.state()["remote"]["status"] == "connecting")
    relay(key="private", port=int(server.split(":")[1]))
    await until(lambda: pc.state()["remote"]["status"] == "ready", 15)
    await pc.set_remote(True, "other.example.com", None)
    assert pc.settings.key == ""  # 다른 서버에 키를 보내지 않는다
    with pytest.raises(Failure, match="server"):
        await pc.set_remote(True, "bad host/../x y", None)
    await pc.set_remote(False, "", None)
    assert pc.state()["remote"]["status"] == "off"


async def test_the_relay_sees_only_encrypted_bytes(make, relay, tmp_path, monkeypatch):
    from engine import tunnel

    seen = []
    send = tunnel.WsStream.write

    async def spy(self, data):
        seen.append(bytes(data))
        await send(self, data)

    monkeypatch.setattr(tunnel.WsStream, "write", spy)
    server, _ = relay()
    pc, phone = await make("PC-NAME", remote=True, server=server), await make("phone", remote=True, server=server)
    (tmp_path / "secret-name.txt").write_bytes(b"secret-content" * 100)
    pc.add_paths([str(tmp_path / "secret-name.txt")])
    pc.send(code=await until(lambda: phone.state()["remote"]["code"]))
    phone.answer((await until(lambda: phone.request))["id"], True)
    await until(lambda: pc.log and phone.log)
    wire = b"".join(seen)
    assert phone.log[0]["error"] == "" and len(wire) > 1400
    assert not any(word in wire for word in (b"secret-name", b"secret-content", b"PC-NAME"))
