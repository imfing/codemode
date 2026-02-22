# Code Mode

CodeMode runs JavaScript and lets the script call Python host tools (built-in capabilities or your own functions).

## Package Split

- `codemode` (core): executor, built-in capabilities (`env`, `fs`, `http`), and TypeScript stub generation (`generate_stubs`).
- `codemode[mcp]` (optional extra): MCP server integration (`CodeModeServer`) that exposes CodeMode over MCP.

The MCP integration is optional so importing `codemode` does not require the MCP SDK.

## Install

Core only:

```bash
pip install codemode
# or
uv add codemode
```

With MCP support:

```bash
pip install 'codemode[mcp]'
# or
uv add 'codemode[mcp]'
```

## MCP Quickstart (`codemode[mcp]`)

`CodeModeServer` exposes a `.mcp` property that returns the underlying `FastMCP` server instance. Use it with any transport the MCP SDK supports.

```python
from codemode import EnvCapability, FsCapability
from codemode.mcp import CodeModeServer

server = CodeModeServer(
    name="codemode-example",
    capabilities=[
        EnvCapability(allowed_keys=["HOME", "USER"]),
        FsCapability(allowed_paths=["./sandbox-data"]),
    ],
    enable_search=True,  # optional; off by default
)

@server.tool()
async def echo(*, text: str, prefix: str = "echo") -> str:
    """Echo a string with a prefix."""
    return f"{prefix}: {text}"

server.mcp.run(transport="stdio")
```

See the runnable example at `examples/mcp_server.py`.

Security note: keep capability permissions narrow in real deployments. The example uses a dedicated `./sandbox-data` path instead of the whole repo, and `enable_search=True` is best reserved for trusted/local clients.

## MCP Tools (`execute` and optional `search`)

- `execute` is always registered. It runs JavaScript through `Executor` and returns a JSON-friendly payload with `success`, `result`, `error`, and `logs`.
- `search` is registered only when `enable_search=True`. It returns deterministic metadata search results over registered capability namespaces, methods, and flat tools.
- If your MCP host/client already knows the tool surface (or you want a smaller exposed tool set), leave `enable_search=False` (the default).

## TypeScript Stubs in MCP `execute`

`CodeModeServer` auto-generates TypeScript declarations and embeds them in the `execute` tool description. The declarations come from Python capability/function signatures plus docstrings.

- Capability `description` becomes JSDoc on the namespace.
- Function docstring first line becomes JSDoc on the method/tool.
- Typed keyword-only params become structured TS arg objects.
- Return annotations are mapped to TS where supported (`str -> string`, `int/float -> number`, `bool -> boolean`, `list[T]`, `dict[str, T]`, unions/optional, etc.).

Example (generated shape):

```ts
/** Echo a string with a prefix. */
echo(args: { text: string, prefix?: string }): Promise<string>;
```

## Host Function Signature Expectations

CodeMode supports two host-function styles for capability methods and flat tools:

- Preferred: keyword-only parameters with type hints, e.g. `async def add(*, a: int, b: int) -> int`
- Supported (legacy/dict-style): a single `args: dict` parameter, e.g. `async def add(args: dict) -> Any`

Keyword-only signatures are preferred because they:

- dispatch cleanly from JS object args (`codemode.<tool>({ ... })`)
- produce precise TypeScript stubs in MCP docs/search metadata

Dict-style functions still work, but stub generation falls back to a generic args type (`Record<string, any>`). Mixed signatures (positional + keyword-only) also fall back to dict-style stubs.
