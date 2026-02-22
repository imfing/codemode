import os
import pytest
from codemode import Executor
from codemode.capabilities import EnvCapability


async def test_env_get_allowed_key():
    os.environ["_TEST_KEY"] = "hello"
    executor = Executor(capabilities=[EnvCapability(allowed_keys=["_TEST_KEY"])])
    code = 'async () => codemode.env.get({ key: "_TEST_KEY" })'
    result = await executor.execute(code)
    executor.close()
    assert result.error is None
    assert result.result == "hello"


async def test_env_get_blocked_key():
    executor = Executor(capabilities=[EnvCapability(allowed_keys=["_TEST_KEY"])])
    code = 'async () => codemode.env.get({ key: "SECRET" })'
    result = await executor.execute(code)
    executor.close()
    assert result.error is not None
    assert "not allowed" in result.error


async def test_env_no_allowed_keys_denies_all():
    os.environ["_TEST_KEY"] = "hello"
    executor = Executor(capabilities=[EnvCapability(allowed_keys=[])])
    code = 'async () => codemode.env.get({ key: "_TEST_KEY" })'
    result = await executor.execute(code)
    executor.close()
    assert result.error is not None
