"""앱 시험의 상대가 되는 진짜 PC 엔진. 한 줄에 JSON 하나씩 명령을 받고 일어난 일을 알린다.

python tests/peer.py 받을_폴더 [터널_서버 [접속_키]]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import discovery, engine as engine_module, settings  # noqa: E402


class NoDiscovery:
    def __init__(self, *_):
        self.peers, self.addresses = {}, ["127.0.0.1"]

    def start(self): ...
    def refresh(self): ...
    async def stop(self): ...
    def forget(self, peer): ...


def say(**event):
    print(json.dumps(event), flush=True)


async def main(folder, server="", key=""):
    if "--near" not in sys.argv:
        discovery.Discovery = NoDiscovery
    engine = engine_module.Engine(settings.Settings(path=Path(folder) / "../peer.json", name="시험 PC", save_path=folder, remote=bool(server), server=server, key=key), port=0)
    publish, seen = engine._publish, {}

    def watch(event):
        publish(event)
        if event["type"] == "finished":
            say(event="finished", error=event["error"], count=event["count"], sending=event["direction"] == "send", peer=event["peer"])
        for name, value in (("request", engine.request), ("code", engine.tunnel and engine.tunnel.code), ("pin", (engine.transfer or {}).get("pin"))):
            if value != seen.get(name):
                seen[name] = value
                if value:
                    say(event=name, value=value)

    engine._publish = watch
    await engine.start()
    say(event="ready", port=engine.listening)
    reader = asyncio.StreamReader()
    await asyncio.get_running_loop().connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)
    while line := await reader.readline():
        order = json.loads(line)
        try:
            if "answer" in order:
                engine.answer(engine.request["id"], order["answer"])
            elif "cancel" in order:
                engine.cancel()
            else:
                engine.clear_files()
                engine.add_paths(order["send"])
                engine.discovery.peers["app"] = {"name": "앱", "os": "android", "addresses": [order.get("host", "127.0.0.1")], "port": order.get("port", 0)}
                engine.send(peer="" if "code" in order else "app", code=order.get("code", ""))
        except engine_module.Failure as failure:
            say(event="refused", error=str(failure))
    await engine.stop()


if __name__ == "__main__":
    asyncio.run(main(*[value for value in sys.argv[1:] if not value.startswith("--")]))
