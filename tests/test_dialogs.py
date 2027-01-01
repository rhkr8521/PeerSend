"""Linux의 파일 고르기 창"""
import os
import sys

import pytest

from engine import dialogs

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux only")


@pytest.mark.parametrize("desktop,tool,separator", [("ubuntu:GNOME", "zenity", "//"), ("KDE", "kdialog", "\n")])
def test_linux_dialog(tmp_path, monkeypatch, desktop, tool, separator):
    picked = ["/home/사람/줄\n바꿈.txt" if tool == "zenity" else "/home/사람/a.txt", "/home/b c.txt"]
    (tmp_path / "answer").write_text(separator.join(picked) + "\n")
    for name in ("zenity", "kdialog"):
        script = tmp_path / name
        script.write_text(f'#!/bin/sh\necho {name} "$@" >{tmp_path}/asked\n/bin/cat {tmp_path}/answer\n')
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    assert dialogs.choose("/home", True) == picked
    asked = (tmp_path / "asked").read_text()
    assert asked.startswith(tool) and "--multiple" in asked and "/home" in asked
    (tmp_path / "answer").write_text("")  # 취소
    assert dialogs.choose("/home", False) == []
    os.unlink(tmp_path / "asked")
