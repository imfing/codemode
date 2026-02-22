from codemode import Executor, RunCompleted, RunFailed


class EchoCapability:
    namespace = "echo"

    def exports(self):
        async def ping(args):
            return f"pong:{args.get('msg', '')}"
        return {"ping": ping}


async def test_capability_namespace_routing():
    executor = Executor(capabilities=[EchoCapability()])
    code = 'async () => codemode.echo.ping({ msg: "hello" })'
    event = await executor.execute(code)
    executor.close()
    assert isinstance(event, RunCompleted)
    assert event.result == "pong:hello"


async def test_flat_fns_still_work_alongside_capabilities():
    executor = Executor(capabilities=[EchoCapability()])
    code = """
    async () => {
      const a = await codemode.add({ a: 1, b: 2 });
      const b = await codemode.echo.ping({ msg: "hi" });
      return { a, b };
    }
    """
    async def add(args):
        return int(args["a"]) + int(args["b"])

    event = await executor.execute(code, fns={"add": add})
    executor.close()
    assert isinstance(event, RunCompleted)
    assert event.result == {"a": 3, "b": "pong:hi"}
