"""창을 여닫는 규칙. 실제 창은 CI의 세 운영체제에서 따로 켜 본다."""
import asyncio
import json
import os
import plistlib
import subprocess
import sys

import pytest

from conftest import KEY, until
from desktop import autostart, instance
from engine.engine import Failure
from engine.settings import Settings


def ask(site, name, body=None):
    return site.client.post(f"/api/{name}", headers=site.auth, json=body or {})


def offer(site, identifier="r1"):
    site.engine.request = {"id": identifier, "name": "아이패드", "os": "ipados", "pin": "1819", "count": 1, "total": 5, "files": [{"name": "a"}]}
    site.engine.changed()


def popups(site):
    return [message["height"] for message in site.shell.sent if message["do"] == "popup"]


async def test_start_and_menu(site):
    assert site.shell.sent[0]["key"] == KEY and site.shell.sent[1]["do"] == "open"
    await until(lambda: site.shell.last("menu"))
    menu = site.shell.last("menu")
    assert "PC · " in menu["status"] and [item and item["id"] for item in menu["items"]] == ["open", "folder", None, "quit"]
    site.shell.tell({"event": "menu", "id": "quit"})
    await until(lambda: site.stopped)


async def test_request_opens_the_small_window(site):
    site.shell.tell({"event": "active", "on": True})
    await asyncio.sleep(0.05)
    offer(site)
    await asyncio.sleep(0.2)
    assert popups(site) == []  # 큰 창을 보고 있으면 그 안에 나온다
    site.engine.request = None
    site.engine.changed()
    site.shell.tell({"event": "active", "on": False})
    await asyncio.sleep(0.05)
    offer(site, "r2")
    await until(lambda: popups(site) == [None])
    for height, expected in ((218, 218), (5000, 600), (0, 0), (100, 0)):  # 닫은 뒤에는 다시 커지지 않는다
        async with ask(site, "popup", {"height": height}) as reply:
            assert reply.status == 200
        assert popups(site)[-1] == expected
    assert not site.stopped


async def test_opening_the_window_replaces_the_small_one(site):
    offer(site)
    await until(lambda: popups(site) == [None])
    site.shell.tell({"event": "menu", "id": "open"})
    await until(lambda: popups(site) == [None, 0])
    assert site.shell.sent[-1]["do"] == "open"


async def test_closing_the_window(site, tmp_path):
    site.shell.tell({"event": "closed"})
    await asyncio.sleep(0.2)
    assert not site.stopped  # 계속 받는다
    async with ask(site, "program", {"background": False}) as reply:
        assert reply.status == 200
    assert json.loads(site.engine.settings.path.read_text())["background"] is False
    await until(lambda: site.stopped)


async def test_closing_during_a_request_waits(site):
    site.engine.settings.background = False
    offer(site)
    await until(lambda: popups(site) == [None])
    site.shell.tell({"event": "closed"})
    await asyncio.sleep(0.2)
    assert not site.stopped
    site.engine.request = None
    async with ask(site, "popup", {"height": 0}) as reply:
        assert reply.status == 200
    await until(lambda: site.stopped)


async def test_quit_button_without_a_tray(site):
    site.shell.tell({"event": "tray", "on": False})
    await until(lambda: site.desktop.state()["tray"] is False)
    async with ask(site, "quit") as reply:
        assert reply.status == 200
    assert site.stopped


def test_background_is_on_by_default(tmp_path):
    path = tmp_path / "s.json"
    assert Settings(path=path).load().background
    path.write_text('{"background": false}')
    assert not Settings(path=path).load().background


def test_only_one_runs(tmp_path):
    first, second = instance.Instance(tmp_path / "s.json"), instance.Instance(tmp_path / "s.json")
    assert first.claim() and not second.claim()
    first.publish(1)
    assert json.loads((tmp_path / "s.run").read_text()) == {"port": 1, "key": first.key}
    if os.name == "posix":
        assert (tmp_path / "s.run").stat().st_mode & 0o077 == 0
    assert not second.show_running(0.5)  # 답하지 않는다
    first._lock.close()
    assert second.claim() and not (tmp_path / "s.run").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="레지스트리는 설치 시험에서 본다")
def test_autostart_files(tmp_path, monkeypatch):
    monkeypatch.setattr(autostart.Path, "home", lambda: tmp_path)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    autostart.switch(True)
    assert autostart.enabled()
    entry = tmp_path / ".config/autostart/peersend.desktop"
    assert "Exec=/usr/bin/peersend --background" in entry.read_text()
    autostart.switch(False)
    autostart.switch(False)
    assert not autostart.enabled() and not entry.exists()
    monkeypatch.setattr(sys, "platform", "darwin")
    for place in ("/Volumes/PeerSend", "/private/var/folders/x/AppTranslocation/1/d"):
        monkeypatch.setattr(sys, "executable", f"{place}/PeerSend.app/Contents/MacOS/PeerSend")
        with pytest.raises(Failure):
            autostart.switch(True)
    monkeypatch.setattr(sys, "executable", "/Applications/PeerSend.app/Contents/MacOS/PeerSend")
    autostart.switch(True)
    assert plistlib.loads((tmp_path / "Library/LaunchAgents/com.rhkr8521.peersend.login.plist").read_bytes())["ProgramArguments"][2] == "/Applications/PeerSend.app"


def test_without_a_screen_it_keeps_running(tmp_path):
    env = {**os.environ, "PEERSEND_CONFIG": str(tmp_path / "s.json"), "PEERSEND_WINDOW": "0", "PEERSEND_TUNNEL": "127.0.0.1:1", "PEERSEND_VERSION_URL": "http://127.0.0.1:1/"}
    first = subprocess.Popen([sys.executable, "peersend.py"], env=env)
    try:
        for _ in range(100):
            if (tmp_path / "s.run").exists():
                break
            first.poll()
            __import__("time").sleep(0.1)
        assert subprocess.run([sys.executable, "peersend.py"], env=env, timeout=40).returncode == 0
        assert first.poll() is None
    finally:
        first.terminate()
        first.wait(10)
