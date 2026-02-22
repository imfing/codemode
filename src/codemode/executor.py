import asyncio
import contextlib
import inspect
import json
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Mapping, Protocol

from jsrun import JavaScriptError, Runtime, RuntimeConfig

HostFn = Callable[..., Awaitable[Any] | Any]


def _is_kwargs_style(fn: "Callable[..., Any]") -> bool:
    """Return True for keyword-only (typed) host fns vs single-dict host fns."""
    try:
        sig = inspect.signature(fn)
    except (ValueError, TypeError):
        return False
    return any(
        p.kind == inspect.Parameter.KEYWORD_ONLY for p in sig.parameters.values()
    )


class Capability(Protocol):
    """Capability contract for executor registration.

    Optional metadata (for example ``description`` used by ``generate_stubs``)
    may be present on implementations and is read via ``getattr``. It is not
    declared here so existing capabilities remain protocol-compatible.
    """

    namespace: str

    def exports(self) -> dict[str, HostFn]: ...


@dataclass
class HostCallRequest:
    call_id: str
    target: str
    input: dict[str, Any]


@dataclass
class RunCompleted:
    result: Any = None
    logs: list[str] | None = None


@dataclass
class RunFailed:
    error: str
    logs: list[str] | None = None


RunEvent = HostCallRequest | RunCompleted | RunFailed


class RunSession:
    def __init__(
        self,
        runtime: Runtime,
        script: str,
        all_fns: dict[str, HostFn],
        timeout_s: float,
    ) -> None:
        self._runtime = runtime
        self._timeout_s = timeout_s
        self.events: asyncio.Queue[RunEvent] = asyncio.Queue()
        self._pending: dict[str, asyncio.Future[Any]] = {}
        self._counter = 0
        self._task = asyncio.create_task(self._run(script, all_fns))

    async def __aenter__(self) -> "RunSession":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.cancel()

    async def _run(self, script: str, all_fns: dict[str, HostFn]) -> None:
        loop = asyncio.get_running_loop()

        async def _dispatch(tool_name: str, args_json: str) -> str:
            args = json.loads(args_json) if args_json else {}
            if not isinstance(args, dict):
                return json.dumps({"error": "Tool args must be an object"})

            fn = all_fns.get(tool_name)
            if fn is not None:
                try:
                    value = fn(**args) if _is_kwargs_style(fn) else fn(args)
                    if inspect.isawaitable(value):
                        value = await value
                    return json.dumps({"result": value})
                except Exception as exc:
                    return json.dumps({"error": str(exc)})

            call_id = str(self._counter)
            self._counter += 1
            fut: asyncio.Future[Any] = loop.create_future()
            self._pending[call_id] = fut
            await self.events.put(
                HostCallRequest(call_id=call_id, target=tool_name, input=args)
            )
            try:
                value = await fut
                return json.dumps({"result": value})
            except Exception as exc:
                return json.dumps({"error": str(exc)})
            finally:
                self._pending.pop(call_id, None)

        try:
            self._runtime.bind_function("__codemode_call", _dispatch)
            out = await self._runtime.eval_async(script, timeout=self._timeout_s)
            if not isinstance(out, dict):
                await self.events.put(RunFailed(error="Invalid response shape"))
                return
            error = out.get("error")
            if error:
                await self.events.put(RunFailed(error=str(error), logs=out.get("logs")))
            else:
                await self.events.put(
                    RunCompleted(result=out.get("result"), logs=out.get("logs"))
                )
        except TimeoutError:
            await self.events.put(RunFailed(error="Execution timed out"))
        except JavaScriptError as exc:
            await self.events.put(RunFailed(error=f"JavaScript runtime error: {exc}"))
        except Exception as exc:
            await self.events.put(RunFailed(error=f"Executor failure: {exc}"))
        finally:
            self._runtime.close()

    async def next_event(self) -> RunEvent:
        return await self.events.get()

    def _get_pending(self, call_id: str) -> "asyncio.Future[Any]":
        fut = self._pending.get(call_id)
        if fut is None or fut.done():
            raise KeyError(f"Unknown or already-settled call_id: {call_id!r}")
        return fut

    async def submit_result(self, call_id: str, value: Any) -> None:
        self._get_pending(call_id).set_result(value)

    async def submit_error(self, call_id: str, error: str) -> None:
        self._get_pending(call_id).set_exception(RuntimeError(error))

    async def cancel(self) -> None:
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(RuntimeError("session cancelled"))
        self._pending.clear()
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task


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
        self._closed = False
        self._capabilities: list[Capability] = capabilities or []

    async def start(
        self, code: str, fns: Mapping[str, HostFn] | None = None
    ) -> RunSession:
        if self._closed:
            raise RuntimeError("Executor is closed")

        all_fns: dict[str, HostFn] = dict(fns or {})
        for cap in self._capabilities:
            for fn_name, fn in cap.exports().items():
                all_fns[f"{cap.namespace}.{fn_name}"] = fn

        namespaces = [cap.namespace for cap in self._capabilities]
        runtime = Runtime(RuntimeConfig(max_heap_size=self._max_heap_bytes))
        script = self._build_script(code, namespaces)
        return RunSession(runtime, script, all_fns, self._timeout_s)

    async def execute(
        self, code: str, fns: Mapping[str, HostFn] | None = None
    ) -> RunCompleted | RunFailed:
        session = await self.start(code, fns=fns)
        try:
            event = await session.next_event()
            while isinstance(event, HostCallRequest):
                await session.submit_error(
                    event.call_id, f"Unknown tool: {event.target!r}"
                )
                event = await session.next_event()
            return event
        finally:
            await session.cancel()

    def close(self) -> None:
        self._closed = True

    async def __aenter__(self) -> "Executor":
        return self

    async def __aexit__(self, *_: object) -> None:
        self.close()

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
            if (err instanceof SyntaxError) {{
              // Fallback: wrap bare statements in an async function.
              try {{
                fn = eval(`(async () => {{\\n${{  {source}  }}\\n}})`);
              }} catch (_) {{
                return {{
                  result: undefined,
                  error: `Code parse error: ${{err.message}}`,
                  logs: __logs
                }};
              }}
            }} else {{
              return {{
                result: undefined,
                error: `Code parse error: ${{err.message}}`,
                logs: __logs
              }};
            }}
          }}

          if (typeof fn !== "function") {{
            // The code evaluated to a non-function value; wrap it as a
            // return expression inside an async function.
            const __val = fn;
            fn = async () => __val;
          }}

          try {{
            const result = await fn();
            return {{ result: result === undefined ? null : result, logs: __logs }};
          }} catch (err) {{
            return {{
              result: undefined,
              error: err?.message ?? String(err),
              logs: __logs
            }};
          }}
        }})()
        """
