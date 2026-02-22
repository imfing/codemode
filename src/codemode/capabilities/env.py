import os
from typing import Any

from codemode.executor import HostFn


class EnvCapability:
    namespace = "env"

    def __init__(self, *, allowed_keys: list[str]) -> None:
        self._allowed: set[str] = set(allowed_keys)

    def exports(self) -> dict[str, HostFn]:
        return {"get": self._get}

    async def _get(self, args: dict[str, Any]) -> str | None:
        key = args.get("key")
        if key not in self._allowed:
            raise ValueError(f"Key {key!r} is not allowed")
        return os.environ.get(str(key))
