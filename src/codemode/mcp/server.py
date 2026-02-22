"""CodeMode MCP server."""

from __future__ import annotations

from importlib import import_module
from typing import Any, Callable, Iterable

from codemode.executor import Capability, Executor, HostFn, RunCompleted, RunFailed

from .registry import MCPRegistry


class CodeModeServer:
    """MCP server wrapper around CodeMode's executor and registry."""

    def __init__(
        self,
        *,
        name: str,
        capabilities: Iterable[Capability] | None = None,
        timeout_s: float = 60.0,
        max_heap_bytes: int = 16 * 1024 * 1024,
        enable_search: bool = False,
    ) -> None:
        self.name = name
        self.capabilities = list(capabilities or [])
        self.timeout_s = timeout_s
        self.max_heap_bytes = max_heap_bytes
        self.enable_search = enable_search
        self.registry = MCPRegistry(self.capabilities)
        self._mcp_server: Any | None = None

    def tool(self) -> Callable[[HostFn], HostFn]:
        """Decorator to register a tool.

        The tool name is taken from the function's ``__name__`` and the
        description from its docstring.

        Example::

            @server.tool()
            async def echo(text: str) -> str:
                \"\"\"Echo the input text.\"\"\"
                return text
        """

        def decorator(fn: HostFn) -> HostFn:
            name = getattr(fn, "__name__", None)
            if not name:
                raise ValueError("tool function must have a __name__")
            registered = self.registry.register_tool(name, fn)
            self._mcp_server = None  # invalidate cached MCP server
            return registered

        return decorator

    def build_executor(self) -> Executor:
        return Executor(
            timeout_s=self.timeout_s,
            max_heap_bytes=self.max_heap_bytes,
            capabilities=self.capabilities,
        )

    def search_tools(self, query: str, *, limit: int = 20) -> dict[str, Any]:
        """Search registered tools/capabilities by name or description."""
        return {
            "query": query,
            "results": self.registry.search(query, limit=limit),
        }

    async def execute_code(self, code: str) -> dict[str, Any]:
        """Run JavaScript and return a transport-agnostic JSON-friendly payload."""
        async with self.build_executor() as executor:
            event = await executor.execute(code, fns=self.registry.tools)
        return self._normalize_execute_result(event)

    def _load_mcp_server_class(self) -> type[Any]:
        try:
            module = import_module("mcp.server.fastmcp")
            return module.FastMCP
        except Exception as exc:  # pragma: no cover
            raise ImportError(
                "MCP SDK is required for transport adapters. "
                "Install with `codemode[mcp]`."
            ) from exc

    @property
    def mcp(self) -> Any:
        """Return the underlying ``FastMCP`` server instance.

        The instance is lazily built and cached.  Registering new tools via
        :meth:`tool` invalidates the cache so subsequent access picks up the
        new tool.

        Use the returned object's own transport methods, e.g.
        ``server.mcp.run(transport="stdio")``.
        """
        if self._mcp_server is not None:
            return self._mcp_server

        mcp_server_cls = self._load_mcp_server_class()
        mcp_server = mcp_server_cls(self.name)

        @mcp_server.tool(
            name="execute",
            description=self.registry.build_execute_tool_description(),
        )
        async def execute(code: str) -> dict[str, Any]:
            return await self.execute_code(code)

        if self.enable_search:

            @mcp_server.tool(
                name="search",
                description="Search registered CodeMode capabilities and tools.",
            )
            async def search(query: str, limit: int = 20) -> dict[str, Any]:
                return self.search_tools(query, limit=limit)

        self._mcp_server = mcp_server
        return mcp_server

    @staticmethod
    def _normalize_execute_result(
        event: RunCompleted | RunFailed,
    ) -> dict[str, Any]:
        if isinstance(event, RunCompleted):
            return {
                "success": True,
                "result": event.result,
                "error": None,
                "logs": list(event.logs or []),
            }
        return {
            "success": False,
            "result": None,
            "error": event.error,
            "logs": list(event.logs or []),
        }
