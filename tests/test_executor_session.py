import asyncio

import pytest

from codemode import Executor, HostCallRequest, RunCompleted, RunFailed


def test_event_types_importable():
    assert HostCallRequest.__name__ == "HostCallRequest"
    assert RunCompleted.__name__ == "RunCompleted"
    assert RunFailed.__name__ == "RunFailed"


async def test_start_completes_without_host_calls():
    executor = Executor()
    session = await executor.start("async () => 42")
    event = await session.next_event()
    await session.cancel()
    assert isinstance(event, RunCompleted)
    assert event.result == 42


async def test_start_emits_host_call_for_unknown_tool():
    executor = Executor()
    code = """
    async () => {
      const v = await codemode.double({ n: 5 });
      return v;
    }
    """
    session = await executor.start(code)
    event = await session.next_event()
    assert isinstance(event, HostCallRequest)
    assert event.target == "double"
    assert event.input == {"n": 5}

    await session.submit_result(event.call_id, 10)
    terminal = await session.next_event()
    await session.cancel()
    assert isinstance(terminal, RunCompleted)
    assert terminal.result == 10


async def test_start_resolves_passed_fns_directly():
    async def triple(n: int) -> int:
        return n * 3

    executor = Executor()
    session = await executor.start(
        "async () => codemode.triple({ n: 4 })",
        fns={"triple": triple},
    )
    event = await session.next_event()
    await session.cancel()
    assert isinstance(event, RunCompleted)
    assert event.result == 12


async def test_unknown_call_id_raises():
    executor = Executor()
    session = await executor.start("async () => 1")
    await session.next_event()  # consume first event
    await session.cancel()
    with pytest.raises(KeyError):
        await session.submit_result("bad-id", 42)


async def test_cancel_with_pending_call_does_not_hang():
    executor = Executor()
    session = await executor.start("async () => codemode.never({})")
    event = await session.next_event()
    assert isinstance(event, HostCallRequest)
    await session.cancel()  # should return without hanging


async def test_closed_executor_raises_on_start():
    executor = Executor()
    executor.close()
    with pytest.raises(RuntimeError, match="closed"):
        await executor.start("async () => 1")


async def test_host_error_surfaces_in_js():
    executor = Executor()
    code = """
    async () => {
      try {
        await codemode.fail({});
      } catch (e) {
        return e.message;
      }
    }
    """
    session = await executor.start(code)
    event = await session.next_event()
    assert isinstance(event, HostCallRequest)
    await session.submit_error(event.call_id, "something went wrong")
    terminal = await session.next_event()
    await session.cancel()
    assert isinstance(terminal, RunCompleted)
    assert terminal.result == "something went wrong"


async def test_logs_present_on_run_completed():
    executor = Executor()
    session = await executor.start('async () => { console.log("hi"); return 1; }')
    event = await session.next_event()
    await session.cancel()
    assert isinstance(event, RunCompleted)
    assert event.logs == ["hi"]


async def test_execute_convenience_wrapper():
    async def add(a: int, b: int) -> int:
        return a + b

    executor = Executor()
    event = await executor.execute(
        "async () => codemode.add({ a: 3, b: 4 })",
        fns={"add": add},
    )
    assert isinstance(event, RunCompleted)
    assert event.result == 7


async def test_execute_returns_run_failed_for_unknown_tool():
    executor = Executor()
    event = await executor.execute("async () => codemode.unknown({})")
    assert isinstance(event, RunFailed)
    assert "unknown" in event.error.lower()


async def test_execute_unknown_tool_preserves_logs():
    executor = Executor()
    event = await executor.execute(
        'async () => { console.log("before"); await codemode.unknown({}); }'
    )
    assert isinstance(event, RunFailed)
    assert "unknown" in event.error.lower()
    assert event.logs == ["before"]


async def test_start_emits_failure_if_runtime_bind_fails(monkeypatch):
    import codemode.executor as executor_mod

    state = {"closed": False}

    class FakeRuntime:
        def __init__(self, *_args, **_kwargs):
            pass

        def bind_function(self, *_args, **_kwargs):
            raise RuntimeError("bind exploded")

        async def eval_async(self, *_args, **_kwargs):
            raise AssertionError("eval_async should not be called")

        def close(self) -> None:
            state["closed"] = True

    monkeypatch.setattr(executor_mod, "Runtime", FakeRuntime)

    executor = Executor()
    session = await executor.start("async () => 1")
    event = await asyncio.wait_for(session.next_event(), timeout=1.0)
    await session.cancel()

    assert isinstance(event, RunFailed)
    assert "bind exploded" in event.error
    assert state["closed"] is True


async def test_executor_context_manager_returns_executor():
    async with Executor() as ex:
        result = await ex.execute("async () => 99")
    assert isinstance(result, RunCompleted)
    assert result.result == 99


async def test_executor_context_manager_closes_on_exit():
    async with Executor() as ex:
        pass
    with pytest.raises(RuntimeError, match="closed"):
        await ex.execute("async () => 1")


async def test_runsession_context_manager_returns_session():
    executor = Executor()
    async with await executor.start("async () => 42") as session:
        event = await session.next_event()
        assert isinstance(event, RunCompleted)
        assert event.result == 42


async def test_runsession_context_manager_cancels_on_exit():
    executor = Executor()
    code = """
    async () => {
      await codemode.never({ value: 1 });
      return 1;
    }
    """
    session = await executor.start(code)
    async with session as active:
        event = await active.next_event()
        assert isinstance(event, HostCallRequest)
        assert event.target == "never"
        assert event.input == {"value": 1}

    with pytest.raises(KeyError):
        await session.submit_result(event.call_id, 123)
