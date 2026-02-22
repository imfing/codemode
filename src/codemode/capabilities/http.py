from typing import Any
from urllib.parse import urlparse

import httpx

from codemode.executor import HostFn


class HttpCapability:
    namespace = "http"

    def __init__(self, *, allowed_hosts: list[str] | None = None) -> None:
        self._allowed_hosts: set[str] | None = (
            set(allowed_hosts) if allowed_hosts is not None else None
        )

    def exports(self) -> dict[str, HostFn]:
        return {"fetch": self._fetch}

    def _check_host(self, url: str) -> None:
        if self._allowed_hosts is None:
            return
        host = urlparse(url).hostname or ""
        if host not in self._allowed_hosts:
            raise ValueError(f"Host {host!r} is not allowed")

    async def _fetch(self, args: dict[str, Any]) -> dict[str, Any]:
        url = str(args["url"])
        self._check_host(url)
        method = str(args.get("method", "GET"))
        headers = dict(args.get("headers") or {})
        body = args.get("body")

        async with httpx.AsyncClient() as client:
            resp = await client.request(method, url, headers=headers, content=body)
            return {
                "status": resp.status_code,
                "headers": dict(resp.headers),
                "body": resp.text,
            }
