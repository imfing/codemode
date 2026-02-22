"""MCP registry and metadata assembly helpers."""

from __future__ import annotations

from typing import Iterable

from codemode.executor import Capability, HostFn
from codemode.stubs import first_doc_line, generate_stubs


def _cap_description(cap: Capability) -> str:
    return (
        getattr(cap, "description", None)
        or getattr(type(cap), "description", None)
        or ""
    )


class MCPRegistry:
    """Stores capabilities and tools, assembles MCP-facing metadata."""

    def __init__(self, capabilities: Iterable[Capability] | None = None) -> None:
        self._capabilities: dict[str, Capability] = {}
        self.tools: dict[str, HostFn] = {}
        for capability in capabilities or ():
            self.add_capability(capability)

    def add_capability(self, capability: Capability) -> Capability:
        namespace = capability.namespace
        if namespace in self._capabilities:
            raise ValueError(f"duplicate capability namespace: {namespace!r}")
        if namespace in self.tools:
            raise ValueError(
                f"capability namespace conflicts with tool name: {namespace!r}"
            )
        self._capabilities[namespace] = capability
        return capability

    def register_tool(self, name: str, fn: HostFn) -> HostFn:
        if name in self.tools:
            raise ValueError(f"duplicate tool: {name!r}")
        if name in self._capabilities:
            raise ValueError(f"tool name conflicts with capability namespace: {name!r}")
        self.tools[name] = fn
        return fn

    def _sorted_capabilities(self) -> list[Capability]:
        return [self._capabilities[ns] for ns in sorted(self._capabilities)]

    def build_execute_tool_description(self) -> str:
        declarations = generate_stubs(self._sorted_capabilities(), flat_fns=self.tools)
        return (
            "Execute JavaScript with CodeMode host tools.\n\n"
            "The `code` parameter accepts either:\n"
            "1. A function expression (e.g. `async () => { ... }`). The "
            "function is called automatically and its return value becomes "
            "the `result`.\n"
            "2. Bare statements (e.g. `const v = await codemode.env.get("
            '{ key: "HOME" }); return v;`). These are auto-wrapped in an '
            "async function. Use `return` to produce a `result`.\n\n"
            "Rules:\n"
            "- `return` a JSON-serializable value (string, number, boolean, "
            "array, or plain object). Avoid returning `undefined`.\n"
            "- `console.log()` output is captured in the `logs` field, not "
            "in `result`.\n"
            "- `await` works in both forms.\n\n"
            "Examples:\n"
            "```js\n"
            "// Function expression\n"
            "async () => {\n"
            '  const val = await codemode.env.get({ key: "HOME" });\n'
            "  return val;\n"
            "}\n"
            "```\n"
            "```js\n"
            "// Bare statements (auto-wrapped)\n"
            'const val = await codemode.env.get({ key: "HOME" });\n'
            "return val;\n"
            "```\n\n"
            "The `codemode` global provides the following TypeScript "
            "declarations:\n\n"
            "```ts\n"
            f"{declarations}\n"
            "```"
        )

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(self, query: str, *, limit: int = 20) -> list[dict[str, str | None]]:
        normalized = query.strip().lower()
        if not normalized or limit <= 0:
            return []

        entries = self._collect_entries()
        scored: list[tuple[int, str, dict[str, str | None]]] = []

        for entry in entries:
            score = self._score(entry, normalized)
            if score > 0:
                scored.append((score, entry["name"] or "", entry))

        scored.sort(key=lambda item: (-item[0], item[1]))
        return [entry for _, _, entry in scored[:limit]]

    def _collect_entries(self) -> list[dict[str, str | None]]:
        entries: list[dict[str, str | None]] = []
        for cap in self._sorted_capabilities():
            namespace = cap.namespace
            entries.append(
                {
                    "name": namespace,
                    "kind": "capability",
                    "description": _cap_description(cap) or None,
                }
            )
            for fn_name, fn in sorted(cap.exports().items()):
                entries.append(
                    {
                        "name": f"{namespace}.{fn_name}",
                        "kind": "method",
                        "description": first_doc_line(fn),
                    }
                )
        for name, fn in sorted(self.tools.items()):
            entries.append(
                {
                    "name": name,
                    "kind": "tool",
                    "description": first_doc_line(fn),
                }
            )
        return entries

    @staticmethod
    def _score(entry: dict[str, str | None], query: str) -> int:
        name = (entry.get("name") or "").lower()
        description = (entry.get("description") or "").lower()
        searchable = f"{name} {description}"

        if query not in searchable:
            return 0

        if name == query:
            return 3
        if query in name:
            return 2
        return 1
