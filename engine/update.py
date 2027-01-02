"""새 버전이 나왔는지 하루에 한 번 확인한다. 내려받거나 설치하지는 않는다."""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import ssl
from typing import Any, Callable

import aiohttp
import certifi

from .version import ENGINE_VERSION

URL = os.getenv("PEERSEND_VERSION_URL", "https://send.peersend.kro.kr/version.json")
EVERY = 24 * 60 * 60


def newer(latest: Any, current: str = ENGINE_VERSION) -> str:
    """지금보다 높은 버전이면 그 번호, 아니면 빈 문자열"""
    if not isinstance(latest, str) or not re.fullmatch(r"\d{1,4}(\.\d{1,4}){2}", latest):
        return ""
    numbers = [tuple(map(int, value.split("."))) for value in (latest, current)]
    return latest if numbers[0] > numbers[1] else ""


async def watch(found: Callable[[str], None]) -> None:
    while True:
        with contextlib.suppress(aiohttp.ClientError, OSError, TimeoutError, ValueError, AttributeError):
            connector = aiohttp.TCPConnector(ssl=ssl.create_default_context(cafile=certifi.where()))
            async with aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=15), trust_env=True) as session:
                async with session.get(URL) as reply:
                    reply.raise_for_status()
                    body = await reply.content.read(2000)
            found(newer(json.loads(body).get("version")))
        await asyncio.sleep(EVERY)
