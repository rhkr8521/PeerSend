"""연결된 Android 기기나 에뮬레이터에서 앱을 시험한다. 앱과 시험 앱을 먼저 설치해 둔다.

PEERSEND_TUNNEL_BIN=... python tests/android_device.py
"""
import hashlib
import os
import re
import subprocess

from phone import Bench, Output

PACKAGE = "com.rhkr8521.p2ptransfer"


def adb(*command, check=True):
    return subprocess.run(["adb", *command], check=check, capture_output=True, text=True).stdout


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    bench = Bench()
    computer = bench.computer
    adb("reverse", f"tcp:{bench.port}", f"tcp:{bench.port}")
    forwarded = int(adb("forward", "tcp:0", "tcp:37021"))
    adb("shell", "pm", "clear", PACKAGE)
    adb("shell", "pm", "grant", PACKAGE, "android.permission.POST_NOTIFICATIONS", check=False)
    adb("logcat", "-c")
    phone = Output(subprocess.Popen(["adb", "logcat", "-s", "-v", "raw", "PeerSendTest"], stdout=subprocess.PIPE, text=True, encoding="utf-8"))
    test = subprocess.Popen(["adb", "shell", "am", "instrument", "-w", "-e", "server", bench.server, "-e", "code", bench.code, "-e", "class", f"{PACKAGE}.RealTransferTest",
                             f"{PACKAGE}.test/androidx.test.runner.AndroidJUnitRunner"], stdout=subprocess.PIPE, text=True)

    def said(word):
        return phone.until(f"phone {word}", lambda line: line.split() if line.split()[:1] == [word] else None)

    try:
        file = bench.folder / "from-computer.jpg"
        file.write_bytes(os.urandom(30_000_001))
        computer.tell(send=[str(file)], code=said("code")[1])
        for way in ("tunnel", "direct"):
            said("request")
            saved = said("saved")
            assert saved[1] == way and saved[-1] == digest(file), saved
            assert computer.event("finished")["error"] == ""
            print("ok received by the phone:", way, flush=True)
            if way == "tunnel":
                computer.tell(send=[str(file)], port=forwarded)
        request = computer.event("request")["value"]
        assert request["os"] == "android" and request["remote"], request
        computer.tell(answer=True)
        sent = said("sent")[1]
        assert [digest(path) for path in computer.inbox.iterdir()] == [sent]
        print("ok sent by the phone", flush=True)
    finally:
        output, _ = test.communicate(timeout=180)
        print(output)
        passed = re.search(r"^OK \(2 tests\)", output, re.M)
        if not passed:
            print(adb("logcat", "-d", "-t", "400", check=False))
        phone.process.kill()
        bench.close()
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
