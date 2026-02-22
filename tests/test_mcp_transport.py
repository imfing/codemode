"""Tests for the .mcp property — FastMCP wiring and caching."""

import sys
import types
from typing import Any

sys.modules.setdefault("mcp", types.ModuleType("mcp"))

from codemode.mcp.server import CodeModeServer  # noqa: E402


class _MathCapability:
    namespace = "math"
    description = "Math helpers"

    def exports(self) -> dict[str, Any]:
        return {"add": self._add}

    async def _add(self, *, a: int, b: int) -> int:
        """Add numbers."""
        return a + b


# ---------------------------------------------------------------------------
# Fake FastMCP for testing without the real MCP SDK
# ---------------------------------------------------------------------------


class _FakeFastMCP:
    instances: list["_FakeFastMCP"] = []

    def __init__(self, name: str):
        self.name = name
        self.tools: list[dict[str, Any]] = []
        _FakeFastMCP.instances.append(self)

    def tool(self, name: str | None = None, description: str | None = None):
        def decorator(fn):
            self.tools.append(
                {
                    "name": name or getattr(fn, "__name__", ""),
                    "description": description,
                    "fn": fn,
                }
            )
            return fn

        return decorator


def _install_fake_fastmcp(monkeypatch) -> type[_FakeFastMCP]:
    _FakeFastMCP.instances.clear()

    mcp_mod = types.ModuleType("mcp")
    server_mod = types.ModuleType("mcp.server")
    fastmcp_mod = types.ModuleType("mcp.server.fastmcp")
    fastmcp_mod.FastMCP = _FakeFastMCP
    server_mod.fastmcp = fastmcp_mod
    mcp_mod.server = server_mod

    monkeypatch.setitem(sys.modules, "mcp", mcp_mod)
    monkeypatch.setitem(sys.modules, "mcp.server", server_mod)
    monkeypatch.setitem(sys.modules, "mcp.server.fastmcp", fastmcp_mod)
    return _FakeFastMCP


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


async def test_mcp_property_registers_tools_with_bound_handlers(monkeypatch):
    fake_cls = _install_fake_fastmcp(monkeypatch)
    server = CodeModeServer(
        name="codemode-test",
        capabilities=[_MathCapability()],
        enable_search=True,
    )

    @server.tool()
    async def ping(*, text: str) -> str:
        """Echo text."""
        return text

    calls: list[tuple[str, int, Any]] = []

    async def _fake_execute_code(self, code: str) -> dict[str, Any]:
        calls.append(("execute", id(self), code))
        return {"success": True, "server_id": id(self), "code": code}

    def _fake_search_tools(self, query: str, *, limit: int = 20) -> dict[str, Any]:
        calls.append(("search", id(self), (query, limit)))
        return {"server_id": id(self), "query": query, "limit": limit}

    server.execute_code = types.MethodType(_fake_execute_code, server)
    server.search_tools = types.MethodType(_fake_search_tools, server)

    sdk = server.mcp

    assert isinstance(sdk, fake_cls)
    assert sdk.name == "codemode-test"
    assert [t["name"] for t in sdk.tools] == ["execute", "search"]

    desc = sdk.tools[0]["description"]
    assert "```ts" in desc
    assert "math: {" in desc
    assert "ping(args: { text: string }): Promise<string>;" in desc

    execute_result = await sdk.tools[0]["fn"]("async () => 123")
    search_result = await sdk.tools[1]["fn"]("math", limit=5)

    assert execute_result["code"] == "async () => 123"
    assert search_result["query"] == "math"
    assert calls == [
        ("execute", id(server), "async () => 123"),
        ("search", id(server), ("math", 5)),
    ]


def test_mcp_property_omits_search_when_disabled(monkeypatch):
    _install_fake_fastmcp(monkeypatch)
    server = CodeModeServer(name="codemode-test", enable_search=False)

    assert [t["name"] for t in server.mcp.tools] == ["execute"]


def test_mcp_property_cache_invalidates_on_new_tool(monkeypatch):
    fake_cls = _install_fake_fastmcp(monkeypatch)
    server = CodeModeServer(name="codemode-test", enable_search=False)

    first = server.mcp
    assert "echo(args:" not in (first.tools[0]["description"] or "")

    @server.tool()
    async def echo(*, text: str) -> str:
        """Echo text."""
        return text

    second = server.mcp

    assert second is not first
    assert len(fake_cls.instances) == 2
    desc = second.tools[0]["description"] or ""
    assert "echo(args: { text: string }): Promise<string>;" in desc


def test_mcp_property_is_cached_across_accesses(monkeypatch):
    fake_cls = _install_fake_fastmcp(monkeypatch)
    server = CodeModeServer(name="codemode-test")

    assert server.mcp is server.mcp
    assert len(fake_cls.instances) == 1
