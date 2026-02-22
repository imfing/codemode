from codemode import Executor, RunCompleted


class EchoCapability:
    namespace = "echo"
    description = "Echo helpers"

    def exports(self):
        async def ping(*, msg: str = "") -> str:
            return f"pong:{msg}"

        return {"ping": ping}


async def test_capability_namespace_routing():
    executor = Executor(capabilities=[EchoCapability()])
    code = 'async () => codemode.echo.ping({ msg: "hello" })'
    event = await executor.execute(code)
    executor.close()
    assert isinstance(event, RunCompleted)
    assert event.result == "pong:hello"


async def test_flat_fns_work_alongside_capabilities():
    executor = Executor(capabilities=[EchoCapability()])
    code = """
    async () => {
      const a = await codemode.add({ a: 1, b: 2 });
      const b = await codemode.echo.ping({ msg: "hi" });
      return { a, b };
    }
    """

    async def add(a: int, b: int) -> int:
        return int(a) + int(b)

    event = await executor.execute(code, fns={"add": add})
    executor.close()
    assert isinstance(event, RunCompleted)
    assert event.result == {"a": 3, "b": "pong:hi"}


async def test_typed_kwargs_flat_fn():
    async def add(*, a: int, b: int) -> int:
        return a + b

    ex = Executor()
    result = await ex.execute(
        "async () => codemode.add({ a: 3, b: 4 })",
        fns={"add": add},
    )
    assert isinstance(result, RunCompleted)
    assert result.result == 7


async def test_typed_kwargs_capability():
    class CalcCapability:
        namespace = "calc"
        description = "Calculator"

        def exports(self):
            return {"multiply": self._multiply}

        async def _multiply(self, *, x: int, y: int) -> int:
            return x * y

    ex = Executor(capabilities=[CalcCapability()])
    result = await ex.execute("async () => codemode.calc.multiply({ x: 6, y: 7 })")
    assert isinstance(result, RunCompleted)
    assert result.result == 42


async def test_positional_params_dispatched_as_kwargs():
    async def double(v: int) -> int:
        return v * 2

    ex = Executor()
    result = await ex.execute(
        "async () => codemode.double({ v: 5 })",
        fns={"double": double},
    )
    assert isinstance(result, RunCompleted)
    assert result.result == 10
