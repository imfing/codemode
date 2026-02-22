import pytest
from codemode import Executor, HostCallRequest, RunCompleted, RunFailed, RunEvent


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
    async def triple(args):
        return args["n"] * 3

    executor = Executor()
    session = await executor.start(
        "async () => codemode.triple({ n: 4 })",
        fns={"triple": triple},
    )
    event = await session.next_event()
    await session.cancel()
    assert isinstance(event, RunCompleted)
    assert event.result == 12
