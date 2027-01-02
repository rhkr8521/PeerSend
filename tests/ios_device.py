"""켜져 있는 iPhone 시뮬레이터에서 앱을 시험한다. xcodebuild build-for-testing을 먼저 해 둔다.

PEERSEND_TUNNEL_BIN=... python tests/ios_device.py <시뮬레이터 UDID> <xcodebuild에 더 넘길 값...>
"""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

from phone import ROOT, Bench, Output

PACKAGE = "com.rhkr8521.PeerSend"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(device, *options):
    bench = Bench()
    computer, near = bench.computer, bench.near()
    talk = bench.folder / "talk"
    talk.touch()
    phone = Output(subprocess.Popen(["tail", "-n", "+1", "-f", str(talk)], stdout=subprocess.PIPE, text=True))
    environment = {"PEERSEND_TALK": str(talk), "PEERSEND_SERVER": bench.server, "PEERSEND_CODE": bench.code}
    test = subprocess.Popen(["xcodebuild", "test-without-building", "-project", str(ROOT / "iOS/PeerSend/PeerSend.xcodeproj"), "-scheme", "PeerSend", "-destination", f"id={device}",
                             "-only-testing:PeerSendUITests", *options], env={**os.environ, **{f"TEST_RUNNER_{name}": value for name, value in environment.items()}})

    def said(*words):
        return phone.until(f"phone {words}", lambda line: line.split() if line.split()[:len(words)] == list(words) else None, 300)

    try:
        file = bench.folder / "from-computer.pdf"
        file.write_bytes(os.urandom(30_000_001))
        computer.tell(send=[str(file)], code=said("code")[1])
        for way in ("tunnel", "direct"):
            said("request")
            said("saved", way)
            assert computer.event("finished")["error"] == ""
            if way == "tunnel":
                computer.tell(send=[str(file)], port=37021)
        container = subprocess.run(["xcrun", "simctl", "get_app_container", device, PACKAGE, "data"], check=True, capture_output=True, text=True).stdout.strip()
        received = {path.name: digest(path) for path in (Path(container) / "Documents").iterdir()}
        assert received == {name: digest(file) for name in ("from-computer.pdf", "from-computer (1).pdf")}, received
        print("ok received by the phone", flush=True)
        for pc, count, words in ((computer, 2, ("sent",)), (near, 1, ("sent", "nearby"))):
            request = pc.event("request")["value"]
            assert request["os"] == "ios" and request["remote"] == (pc is computer), request
            pc.tell(answer=True)
            said(*words)
            sizes = [path.stat().st_size for path in pc.inbox.iterdir()]
            assert len(sizes) == count and min(sizes) > 10_000, sizes
            print("ok sent by the phone", words, flush=True)
    finally:
        status = test.wait(timeout=300)
        phone.process.kill()
        bench.close()
    if status:
        raise SystemExit(status)


if __name__ == "__main__":
    main(*sys.argv[1:])
