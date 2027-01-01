"""Mac에서 PC 프로그램이 macOS의 Bonjour와 서로를 찾는지 본다."""
import asyncio
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.discovery import Discovery, local_addresses  # noqa: E402

OTHER = "00000000000000aa"


async def main():
    print("addresses", local_addresses(), flush=True)
    register = subprocess.Popen(["dns-sd", "-R", OTHER, "_peersend._tcp", "local", "37099", "v=2", f"id={OTHER}", "n=Bonjour", "os=ios"], stdout=subprocess.DEVNULL)
    browse = subprocess.Popen(["dns-sd", "-B", "_peersend._tcp", "local"], stdout=subprocess.PIPE, text=True)
    ours = Discovery(lambda: "이 PC", "macos", 37098, lambda: None)
    ours.start()
    await asyncio.sleep(12)
    peers, mine = dict(ours.peers), ours.id
    await ours.stop()
    register.kill()
    browse.kill()
    seen = mine in browse.communicate()[0]
    print("Bonjour sees the program:", seen, "/ the program sees Bonjour:", peers, flush=True)
    if not seen or OTHER not in peers:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
