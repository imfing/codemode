"""Minimal MCP stdio server for codemode[mcp].

Run with:
    uv run python examples/mcp_server.py

Connect an MCP client over stdio.
"""

from __future__ import annotations

from codemode import EnvCapability, FsCapability
from codemode.mcp import CodeModeServer

server = CodeModeServer(
    name="example",
    capabilities=[
        EnvCapability(allowed_keys=["USER"]),
        FsCapability(allowed_paths=["./examples"]),
    ],
    enable_search=True,
)


@server.tool()
def add(a: int, b: int) -> int:
    """Add two numbers"""
    return a + b


if __name__ == "__main__":
    server.mcp.run(transport="streamable-http")
