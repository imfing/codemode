import os
import pytest
from codemode import Executor
from codemode.capabilities import EnvCapability, FsCapability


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


async def test_fs_read_allowed_path(tmp_path):
    (tmp_path / "hello.txt").write_text("world")
    executor = Executor(capabilities=[FsCapability(allowed_paths=[str(tmp_path)])])
    code = f'async () => codemode.fs.read({{ path: "{tmp_path}/hello.txt" }})'
    result = await executor.execute(code)
    executor.close()
    assert result.error is None
    assert result.result == "world"


async def test_fs_write_then_read(tmp_path):
    executor = Executor(capabilities=[FsCapability(allowed_paths=[str(tmp_path)])])
    code = f"""
    async () => {{
      await codemode.fs.write({{ path: "{tmp_path}/out.txt", content: "hi" }});
      return await codemode.fs.read({{ path: "{tmp_path}/out.txt" }});
    }}
    """
    result = await executor.execute(code)
    executor.close()
    assert result.error is None
    assert result.result == "hi"


async def test_fs_blocked_path(tmp_path):
    executor = Executor(capabilities=[FsCapability(allowed_paths=[str(tmp_path)])])
    code = 'async () => codemode.fs.read({ path: "/etc/passwd" })'
    result = await executor.execute(code)
    executor.close()
    assert result.error is not None
    assert "not within allowed" in result.error


async def test_fs_path_traversal_blocked(tmp_path):
    executor = Executor(capabilities=[FsCapability(allowed_paths=[str(tmp_path)])])
    code = f'async () => codemode.fs.read({{ path: "{tmp_path}/../etc/passwd" }})'
    result = await executor.execute(code)
    executor.close()
    assert result.error is not None
    assert "not within allowed" in result.error
