"""MCP integration package for CodeMode."""

try:
    import mcp as _mcp_sdk  # type: ignore[import-not-found]
except ModuleNotFoundError as exc:
    if exc.name not in (None, "mcp"):
        raise
    raise ModuleNotFoundError(
        "codemode.mcp requires the optional MCP SDK dependency. "
        "Install with `pip install codemode[mcp]`."
    ) from exc
else:
    del _mcp_sdk
    from .server import CodeModeServer


__all__ = ["CodeModeServer"]
