import asyncio
import inspect
import json
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Mapping, Protocol

from jsrun import Runtime, RuntimeConfig, JavaScriptError


HostFn = Callable[[dict[str, Any]], Awaitable[Any] | Any]


class Capability(Protocol):
    namespace: str
    def exports(self) -> dict[str, HostFn]: ...


@dataclass
class ExecutionResult:
    result: Any = None
    error: str | None = None
    logs: list[str] | None = None


class SupportsExecute(Protocol):
    async def execute(self, code: str, fns: Mapping[str, HostFn]) -> ExecutionResult: ...


class Executor:
    def __init__(
        self,
        *,
        timeout_s: float = 60.0,
        max_heap_bytes: int = 16 * 1024 * 1024,
        capabilities: list[Capability] | None = None,
    ) -> None:
        self._timeout_s = timeout_s
        self._max_heap_bytes = max_heap_bytes
        self._lock = asyncio.Lock()
        self._runtime = Runtime(RuntimeConfig(max_heap_size=self._max_heap_bytes))
        self._closed = False
        self._capabilities: list[Capability] = capabilities or []

    async def execute(self, code: str, fns: Mapping[str, HostFn] | None = None) -> ExecutionResult:
        if self._closed:
            return ExecutionResult(error="Executor is closed")

        all_fns: dict[str, HostFn] = dict(fns or {})
        for cap in self._capabilities:
            for fn_name, fn in cap.exports().items():
                all_fns[f"{cap.namespace}.{fn_name}"] = fn

        async def _dispatch(tool_name: str, args_json: str) -> str:
            fn = all_fns.get(tool_name)
            if fn is None:
                return json.dumps({"error": f"Tool {tool_name} not found"})

            try:
                args = json.loads(args_json) if args_json else {}
                if not isinstance(args, dict):
                    return json.dumps({"error": "Tool args must be an object"})

                value = fn(args)
                if inspect.isawaitable(value):
                    value = await value
                return json.dumps({"result": value})
            except Exception as exc:
                return json.dumps({"error": str(exc)})

        self._runtime.bind_function("__codemode_call", _dispatch)

        namespaces = [cap.namespace for cap in self._capabilities]
        script = self._build_script(code, namespaces)
        async with self._lock:
            try:
                out = await self._runtime.eval_async(script, timeout=self._timeout_s)
            except TimeoutError:
                return ExecutionResult(error="Execution timed out")
            except JavaScriptError as exc:
                return ExecutionResult(error=f"JavaScript runtime error: {exc}")
            except Exception as exc:
                return ExecutionResult(error=f"Executor failure: {exc}")

        if not isinstance(out, dict):
            return ExecutionResult(error="Executor returned invalid response shape")

        return ExecutionResult(
            result=out.get("result"), error=out.get("error"), logs=out.get("logs")
        )

    def close(self) -> None:
        if not self._closed:
            self._runtime.close()
            self._closed = True

    @staticmethod
    def _build_script(code: str, namespaces: list[str]) -> str:
        source = json.dumps(code)
        ns_json = json.dumps(namespaces)
        return f"""
        (async () => {{
          const __logs = [];
          console.log = (...a) => __logs.push(a.map(String).join(" "));
          console.warn = (...a) => __logs.push("[warn] " + a.map(String).join(" "));
          console.error = (...a) => __logs.push("[error] " + a.map(String).join(" "));

          const __ns = new Set({ns_json});
          const __call = (key) => async (args) => {{
            const resJson = await __codemode_call(key, JSON.stringify(args ?? {{}}));
            const data = JSON.parse(resJson);
            if (data.error) throw new Error(data.error);
            return data.result;
          }};

          const codemode = new Proxy({{}}, {{
            get: (_, key) => __ns.has(key)
              ? new Proxy({{}}, {{ get: (_, fn) => __call(`${{key}}.${{fn}}`) }})
              : __call(key)
          }});

          let fn;
          try {{
            fn = eval({source});
          }} catch (err) {{
            return {{ result: undefined, error: `Code parse error: ${{err.message}}`, logs: __logs }};
          }}

          if (typeof fn !== "function") {{
            return {{
              result: undefined,
              error: "Code must evaluate to a function (e.g. async () => {{ ... }})",
              logs: __logs
            }};
          }}

          try {{
            const result = await fn();
            return {{ result, logs: __logs }};
          }} catch (err) {{
            return {{
              result: undefined,
              error: err?.message ?? String(err),
              logs: __logs
            }};
          }}
        }})()
        """
