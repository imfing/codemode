import os

from codemode.executor import HostFn


class EnvCapability:
    namespace = "env"
    description = "Read environment variables from an allowlist"

    def __init__(self, *, allowed_keys: list[str]) -> None:
        self._allowed: set[str] = set(allowed_keys)

    def exports(self) -> dict[str, HostFn]:
        return {"get": self._get}

    async def _get(self, *, key: str) -> str | None:
        """Return the value of an environment variable, or null if unset."""
        if key not in self._allowed:
            raise ValueError(f"Key {key!r} is not allowed")
        return os.environ.get(key)
