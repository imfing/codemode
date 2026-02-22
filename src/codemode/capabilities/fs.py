import asyncio
from pathlib import Path

from codemode.executor import HostFn


class FsCapability:
    namespace = "fs"
    description = "Sandboxed file-system access within allowed paths"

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

    async def _read(self, *, path: str) -> str:
        """Read a file and return its contents as UTF-8 text."""
        checked = self._check_path(path)
        return await asyncio.to_thread(checked.read_text)

    async def _write(self, *, path: str, content: str) -> None:
        """Write text content to a file, creating it if it does not exist."""
        checked = self._check_path(path)
        await asyncio.to_thread(checked.write_text, content)
