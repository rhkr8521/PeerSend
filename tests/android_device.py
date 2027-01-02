"""연결된 Android 기기나 에뮬레이터에서 앱을 시험한다. 앱과 시험 앱을 먼저 설치해 둔다.

PEERSEND_TUNNEL_BIN=... python tests/android_device.py
"""
import hashlib
import os
import re
import subprocess
import time

from phone import Bench, Output

PACKAGE = "com.rhkr8521.p2ptransfer"


def adb(*command, check=True):
    return subprocess.run(["adb", *command], check=check, capture_output=True, text=True).stdout


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wait_for_wifi():
    """막 켠 에뮬레이터는 모바일 데이터에서 Wi-Fi로 바꾸면서 하던 연결을 끊는다."""
    adb("shell", "svc", "data", "disable")
    for _ in range(60):
        if "inet " in adb("shell", "ip", "-4", "addr", "show", "wlan0", check=False) and "1 received" in adb("shell", "ping", "-c", "1", "-W", "2", "10.0.2.2", check=False):
            return
        time.sleep(2)
    raise SystemExit("no Wi-Fi: " + adb("shell", "ip", "addr", check=False))


def main():
    bench = Bench()
    computer = bench.computer
    if adb("get-serialno").startswith("emulator-"):  # adb로 큰 파일을 내보내면 연결이 가끔 끊긴다
        host = ["-e", "host", "10.0.2.2"]  # 에뮬레이터에서 본 이 컴퓨터
        wait_for_wifi()
    else:
        host = []
        adb("reverse", f"tcp:{bench.port}", f"tcp:{bench.port}")
    adb("shell", "am", "force-stop", PACKAGE)
    # pm clear를 쓰면 Android 10이 조금 뒤에 이 앱이 만든 파일의 주인 표시까지 지운다. 늦으면 시험에서 방금 받은 파일이 앱에 보이지 않는다
    adb("shell", f"run-as {PACKAGE} sh -c 'rm -rf files shared_prefs cache; mkdir files; echo [] >files/received.json'")
    adb("shell", "pm", "grant", PACKAGE, "android.permission.POST_NOTIFICATIONS", check=False)
    adb("logcat", "-c")
    phone = Output(subprocess.Popen(["adb", "logcat", "-s", "-v", "raw", "PeerSendTest"], stdout=subprocess.PIPE, text=True, encoding="utf-8"))
    test = subprocess.Popen(["adb", "shell", "am", "instrument", "-w", "-e", "server", bench.server, "-e", "code", bench.code, *host, "-e", "class", f"{PACKAGE}.RealTransferTest",
                             f"{PACKAGE}.test/androidx.test.runner.AndroidJUnitRunner"], stdout=subprocess.PIPE, text=True)

    def said(word):
        return phone.until(f"phone {word}", lambda line: line.split() if line.split()[:1] == [word] else None)

    def received(way):
        said("request")
        saved = said("saved")
        assert saved[1] == way and saved[-1] == digest(file), saved
        assert computer.event("finished")["error"] == ""
        print("ok received by the phone:", way, flush=True)

    try:
        file = bench.folder / "from-computer.jpg"
        file.write_bytes(os.urandom(30_000_001))
        _, code, port = said("code")
        forwarded = int(adb("forward", "tcp:0", f"tcp:{port}"))
        computer.tell(send=[str(file)], code=code)
        received("tunnel")
        adb("shell", "rm /sdcard/Download/PeerSend/*")  # 다른 앱이 지워도 같은 이름으로 다시 받을 수 있다
        computer.tell(send=[str(file)], port=forwarded)
        received("direct")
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
            print("== computer", *computer.seen, "== phone", *phone.seen, sep="\n")
            print(adb("logcat", "-d", "-t", "400", check=False))
        phone.process.kill()
        bench.close()
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
