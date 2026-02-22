import asyncio
from pathlib import Path
from typing import Any

from codemode.executor import HostFn


class FsCapability:
    namespace = "fs"

    def __init__(self, *, allowed_paths: list[str]) -> None:
        self._allowed = [Path(p).resolve() for p in allowed_paths]

    def exports(self) -> dict[str, HostFn]:
        return {"read": self._read, "write": self._write}

    def _check_path(self, raw: str) -> Path:
        resolved = Path(raw).resolve()
        for allowed in self._allowed:
            try:
                resolved.relative_to(allowed)
                return resolved
            except ValueError:
                continue
        raise ValueError(f"Path {raw!r} is not within allowed paths")

    async def _read(self, args: dict[str, Any]) -> str:
        path = self._check_path(str(args["path"]))
        return await asyncio.to_thread(path.read_text)

    async def _write(self, args: dict[str, Any]) -> None:
        path = self._check_path(str(args["path"]))
        await asyncio.to_thread(path.write_text, str(args["content"]))
