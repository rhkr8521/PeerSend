"""홈페이지의 언어, 링크, 보안 헤더를 확인한다: python tests/homepage.py http://127.0.0.1:3000"""
import gzip
import http.client
import json
import re
import sys
import time
from urllib.parse import urlsplit

base = urlsplit(sys.argv[1])
PAGES = ["/", "/status", "/tunnel-server", "/linux", "/notice", "/open-source-licenses", "/privacy", "/terms"]


def get(path, **headers):
    connection = (http.client.HTTPSConnection if base.scheme == "https" else http.client.HTTPConnection)(base.hostname, base.port, timeout=10)
    connection.request("GET", path, headers={name.replace("_", "-"): value for name, value in headers.items()})
    answer = connection.getresponse()
    return answer, answer.read()


def language(path, **headers):
    return re.search(r'<html lang="(\w+)"', get(path, **headers)[1].decode())[1]


for _ in range(50):
    try:
        get("/")
        break
    except OSError:
        time.sleep(0.1)

# 주소의 lang이 먼저이고, 없으면 브라우저 언어. 한국어가 아니면 영어
for path in [*PAGES, "/nothing"]:
    assert language(path, Accept_Language="ko-KR,ko;q=0.9") == "ko", path
    assert language(path, Accept_Language="ja,ko;q=0.5") == language(path) == "en", path
    assert language(path + "?lang=ko", Accept_Language="en") == "ko" and language(path + "?lang=fr", Accept_Language="ko") == "en", path

seen = set()
for path in PAGES:
    for lang in ("ko", "en"):
        answer, body = get(f"{path}?lang={lang}")
        html = body.decode()
        assert answer.status == 200 and answer.headers["Cache-Control"] == "no-cache" and "Accept-Language" in answer.headers["Vary"], path
        policy = answer.headers["Content-Security-Policy"]
        assert "default-src 'none'" in policy and "unsafe" not in policy and answer.headers["X-Content-Type-Options"] == "nosniff", policy
        assert not re.search(r"<script(?! src=)|\sstyle=|\son\w+=|undefined|\[object", html), f"{path}: 정책에 막히는 코드나 빈 값"
        zipped, packed = get(f"{path}?lang={lang}", Accept_Encoding="gzip")
        assert zipped.headers["Content-Encoding"] == "gzip" and gzip.decompress(packed) == body, path
        for link in re.findall(r'(?:href|src)="(/[^"]*)"', html):
            target, _, anchor = link.replace("&#38;", "&").partition("#")
            if (link not in seen) and not seen.add(link):
                answer, body = get(target)
                assert answer.status == 200, f"{path}: {link} {answer.status}"
                assert not anchor or f'id="{anchor}"' in body.decode(), f"{path}: {link}"
                if target.startswith("/assets/"):
                    assert "immutable" in answer.headers["Cache-Control"], link

for path in ("/nothing", "/ko/index", "/ko/index.html", "/index", "/404", "/assets", "/api/tunnel-status", "/..%2f..%2fetc/passwd", "/.git/config"):
    assert get(path)[0].status in (400, 404), path
for path, to in (("/terms/", "/terms"), ("//example.com/", ""), ("/%5cexample.com/", ""), ("/%09/example.com/", ""), ("/a%0d%0aX-Bad:%201/", "")):
    answer, _ = get(path)
    place = answer.headers.get("Location", "")
    assert answer.status in (301, 404) and place == to and "X-Bad" not in answer.headers, (path, place)
# 설치된 프로그램이 여기서 새 버전을 확인한다. 2.1.0까지는 /download를 연다
answer, body = get("/version.json")
assert answer.headers["Cache-Control"] == "no-cache" and re.fullmatch(r"\d+\.\d+\.\d+", json.loads(body)["version"]), body
answer, _ = get("/download")
assert answer.status == 302 and answer.headers["Location"] == "/#download"
# 켜지면 바로 공개 터널을 확인하고 기록한다. 기록의 원본은 내려 주지 않는다
for _ in range(60):
    answer, body = get("/status.json", Accept_Encoding="identity")
    if answer.status == 200:
        break
    time.sleep(0.5)
state = json.loads(body)
assert state["now"] == "up" and len(state["days"]) == 90 and time.time() * 1000 - state["checked"] < 300_000, state
assert answer.headers["Cache-Control"] == "no-cache" and answer.headers["Content-Type"] == "application/json"
assert get("/history.json")[0].status == get("/public/status.json")[0].status == 404
print("ok", len(PAGES) * 2, "pages,", len(seen), "links")
