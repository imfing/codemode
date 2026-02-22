"""Tests for codemode.mcp — server API, registry, execute, and search."""

import builtins
import importlib
import sys
import types
from typing import Any

import pytest

from codemode.capabilities import EnvCapability, FsCapability, HttpCapability

sys.modules.setdefault("mcp", types.ModuleType("mcp"))

from codemode.mcp.registry import MCPRegistry  # noqa: E402
from codemode.mcp.server import CodeModeServer  # noqa: E402

# ---------------------------------------------------------------------------
# Shared test capabilities
# ---------------------------------------------------------------------------


class _MathCapability:
    namespace = "math"
    description = "Math helpers"

    def exports(self) -> dict[str, Any]:
        return {"add": self._add}

    async def _add(self, *, a: int, b: int) -> int:
        """Add numbers."""
        return a + b


class _AlphaCapability:
    namespace = "alpha"
    description = "Alpha tools"

    def exports(self) -> dict[str, Any]:
        return {"sum": self._sum}

    async def _sum(self, *, a: int, b: int) -> int:
        """Add numbers."""
        return a + b


class _ZetaCapability:
    namespace = "zeta"
    description = "Zeta tools"

    def exports(self) -> dict[str, Any]:
        return {"noop": self._noop}

    async def _noop(self) -> None:
        return None


async def _ping(*, message: str) -> str:
    """Echo the message."""
    return message


async def _status(*, ok: bool) -> bool:
    return ok


# ---------------------------------------------------------------------------
# Import guards
# ---------------------------------------------------------------------------


def _clear_module_cache() -> None:
    for name in list(sys.modules):
        if name == "codemode" or name.startswith("codemode."):
            sys.modules.pop(name, None)


def test_importing_codemode_root_does_not_require_mcp_sdk(monkeypatch):
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name == "mcp":
            raise AssertionError("codemode root import should not import the mcp SDK")
        return original_import(name, *args, **kwargs)

    _clear_module_cache()
    monkeypatch.setattr(builtins, "__import__", guarded_import)

    module = importlib.import_module("codemode")

    assert module is not None
    assert "codemode.mcp" not in sys.modules


def test_importing_codemode_mcp_without_sdk_raises_helpful_error(monkeypatch):
    original_import = builtins.__import__

    def missing_mcp_import(name, *args, **kwargs):
        if name == "mcp":
            raise ModuleNotFoundError("No module named 'mcp'")
        return original_import(name, *args, **kwargs)

    _clear_module_cache()
    monkeypatch.setattr(builtins, "__import__", missing_mcp_import)

    with pytest.raises(ModuleNotFoundError) as excinfo:
        importlib.import_module("codemode.mcp")

    message = str(excinfo.value)
    assert "codemode[mcp]" in message
    assert "pip install" in message


def test_codemode_mcp_exports_real_server_class_when_sdk_is_available():
    module = importlib.import_module("codemode.mcp")
    from codemode.mcp.server import CodeModeServer as ServerClass

    assert module.CodeModeServer is ServerClass


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


def test_duplicate_capability_namespace_rejected():
    class _DuplicateAlpha:
        namespace = "alpha"
        description = "Duplicate"

        def exports(self) -> dict[str, Any]:
            return {}

    with pytest.raises(ValueError, match="duplicate capability namespace"):
        MCPRegistry(capabilities=[_AlphaCapability(), _DuplicateAlpha()])


def test_duplicate_tool_name_rejected():
    registry = MCPRegistry()
    registry.register_tool("ping", _ping)

    with pytest.raises(ValueError, match="duplicate tool"):
        registry.register_tool("ping", _status)


def test_tool_name_conflicting_with_capability_namespace_rejected():
    registry = MCPRegistry(capabilities=[_AlphaCapability()])

    with pytest.raises(ValueError, match="conflicts with capability namespace"):
        registry.register_tool("alpha", _ping)


def test_execute_tool_description_includes_stubs_in_stable_order():
    a = MCPRegistry(capabilities=[_ZetaCapability(), _AlphaCapability()])
    a.register_tool("status", _status)
    a.register_tool("ping", _ping)

    b = MCPRegistry(capabilities=[_AlphaCapability(), _ZetaCapability()])
    b.register_tool("ping", _ping)
    b.register_tool("status", _status)

    desc_a = a.build_execute_tool_description()
    desc_b = b.build_execute_tool_description()

    assert desc_a == desc_b
    assert "```ts" in desc_a
    assert "alpha: {" in desc_a
    assert "zeta: {" in desc_a
    assert desc_a.index("alpha: {") < desc_a.index("zeta: {")
    assert "sum(args: { a: number, b: number }): Promise<number>;" in desc_a
    assert "ping(args: { message: string }): Promise<string>;" in desc_a
    assert desc_a.index("ping(args:") < desc_a.index("status(args:")


# ---------------------------------------------------------------------------
# Server API
# ---------------------------------------------------------------------------


def test_constructor_stores_name_capabilities_and_settings():
    cap = _MathCapability()
    server = CodeModeServer(
        name="codemode-test",
        capabilities=[cap],
        timeout_s=12.5,
        max_heap_bytes=12345,
        enable_search=True,
    )

    assert server.name == "codemode-test"
    assert server.capabilities == [cap]
    assert server.timeout_s == 12.5
    assert server.max_heap_bytes == 12345
    assert server.enable_search is True


def test_tool_decorator_registers_by_name_and_docstring():
    server = CodeModeServer(name="codemode-test")

    @server.tool()
    async def ping(*, message: str) -> str:
        """Ping tool."""
        return message

    assert list(server.registry.tools) == ["ping"]
    assert server.registry.tools["ping"] is ping


def test_tool_decorator_duplicate_tool_name_raises_clear_error():
    server = CodeModeServer(name="codemode-test")

    @server.tool()
    async def ping(*, message: str) -> str:
        return message

    with pytest.raises(ValueError, match="duplicate tool"):

        @server.tool()
        async def ping(*, message: str) -> str:
            return message


def test_build_executor_passes_settings():
    cap = _MathCapability()
    server = CodeModeServer(
        name="codemode-test",
        capabilities=[cap],
        timeout_s=7.0,
        max_heap_bytes=9999,
    )

    executor = server.build_executor()
    assert executor._capabilities == [cap]
    assert executor._timeout_s == 7.0
    assert executor._max_heap_bytes == 9999


# ---------------------------------------------------------------------------
# Execute
# ---------------------------------------------------------------------------


async def test_execute_success():
    server = CodeModeServer(name="codemode-test")

    payload = await server.execute_code(
        'async () => { console.log("hi"); return 123; }'
    )

    assert payload == {
        "success": True,
        "result": 123,
        "error": None,
        "logs": ["hi"],
    }


async def test_execute_unknown_tool():
    server = CodeModeServer(name="codemode-test")

    payload = await server.execute_code(
        'async () => { console.log("before"); await codemode.unknown({}); }'
    )

    assert payload["success"] is False
    assert payload["result"] is None
    assert payload["logs"] == ["before"]
    assert "unknown tool" in payload["error"].lower()


async def test_execute_parse_error():
    server = CodeModeServer(name="codemode-test")
    payload = await server.execute_code("async () => {")

    assert payload["success"] is False
    assert payload["logs"] == []
    assert "parse error" in payload["error"].lower()


async def test_execute_runtime_error():
    server = CodeModeServer(name="codemode-test")
    payload = await server.execute_code('async () => { throw new Error("boom"); }')

    assert payload["success"] is False
    assert payload["error"] == "boom"


async def test_execute_with_tools_and_capabilities():
    server = CodeModeServer(name="codemode-test", capabilities=[_MathCapability()])

    @server.tool()
    async def echo(*, text: str) -> str:
        """Echo string."""
        return text

    payload = await server.execute_code(
        """
        async () => {
          const sum = await codemode.math.add({ a: 2, b: 5 });
          const word = await codemode.echo({ text: "ok" });
          return `${word}:${sum}`;
        }
        """
    )

    assert payload == {
        "success": True,
        "result": "ok:7",
        "error": None,
        "logs": [],
    }


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------


def test_search_finds_namespace_methods():
    server = CodeModeServer(
        name="codemode-test",
        capabilities=[FsCapability(allowed_paths=["."])],
    )

    payload = server.search_tools("fs")
    names = [item["name"] for item in payload["results"]]

    assert payload["query"] == "fs"
    assert "fs.read" in names
    assert "fs.write" in names


def test_search_finds_by_function_name():
    server = CodeModeServer(
        name="codemode-test",
        capabilities=[HttpCapability()],
    )

    payload = server.search_tools("fetch")
    assert payload["results"][0]["name"] == "http.fetch"


def test_search_finds_by_description():
    server = CodeModeServer(
        name="codemode-test",
        capabilities=[EnvCapability(allowed_keys=[])],
    )

    payload = server.search_tools("environment")
    names = [item["name"] for item in payload["results"]]
    assert "env" in names or "env.get" in names


def test_search_empty_and_no_match():
    server = CodeModeServer(
        name="codemode-test",
        capabilities=[EnvCapability(allowed_keys=[])],
    )

    assert server.search_tools("") == {"query": "", "results": []}
    assert server.search_tools("definitely-no-match") == {
        "query": "definitely-no-match",
        "results": [],
    }


def test_search_results_are_stable_and_bounded():
    server = CodeModeServer(name="codemode-test")

    for i in range(30):
        name = f"bulk{i:02d}"

        async def _tool(*, value: str, _i: int = i) -> str:
            """Bulk search target."""
            return f"{_i}:{value}"

        _tool.__name__ = name
        server.tool()(_tool)

    first = server.search_tools("bulk")
    second = server.search_tools("bulk")

    assert first == second
    assert len(first["results"]) == 20
    assert [item["name"] for item in first["results"][:5]] == [
        "bulk00",
        "bulk01",
        "bulk02",
        "bulk03",
        "bulk04",
    ]
