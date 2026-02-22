from typing import Any
from urllib.parse import urlparse

import httpx

from codemode.executor import HostFn


class HttpCapability:
    namespace = "http"
    description = "Make outbound HTTP requests to allowed hosts"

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

    async def _fetch(
        self,
        *,
        url: str,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        body: str | None = None,
    ) -> dict[str, Any]:
        """Make an HTTP request and return status, headers, and body."""
        self._check_host(url)
        async with httpx.AsyncClient() as client:
            resp = await client.request(
                method,
                url,
                headers=dict(headers or {}),
                content=body,
            )
            return {
                "status": resp.status_code,
                "headers": dict(resp.headers),
                "body": resp.text,
            }
