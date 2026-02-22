import os
from unittest.mock import AsyncMock, MagicMock, patch

from codemode import Executor, RunCompleted, RunFailed
from codemode.capabilities import EnvCapability, FsCapability, HttpCapability


async def test_env_get_allowed_key():
    os.environ["_TEST_KEY"] = "hello"
    executor = Executor(capabilities=[EnvCapability(allowed_keys=["_TEST_KEY"])])
    event = await executor.execute('async () => codemode.env.get({ key: "_TEST_KEY" })')
    executor.close()
    assert isinstance(event, RunCompleted)
    assert event.result == "hello"


async def test_env_get_blocked_key():
    executor = Executor(capabilities=[EnvCapability(allowed_keys=["_TEST_KEY"])])
    event = await executor.execute('async () => codemode.env.get({ key: "SECRET" })')
    executor.close()
    assert isinstance(event, RunFailed)
    assert "not allowed" in event.error


async def test_env_no_allowed_keys_denies_all():
    os.environ["_TEST_KEY"] = "hello"
    executor = Executor(capabilities=[EnvCapability(allowed_keys=[])])
    event = await executor.execute('async () => codemode.env.get({ key: "_TEST_KEY" })')
    executor.close()
    assert isinstance(event, RunFailed)


async def test_fs_read_allowed_path(tmp_path):
    (tmp_path / "hello.txt").write_text("world")
    executor = Executor(capabilities=[FsCapability(allowed_paths=[str(tmp_path)])])
    event = await executor.execute(
        f'async () => codemode.fs.read({{ path: "{tmp_path}/hello.txt" }})'
    )
    executor.close()
    assert isinstance(event, RunCompleted)
    assert event.result == "world"


async def test_fs_write_then_read(tmp_path):
    executor = Executor(capabilities=[FsCapability(allowed_paths=[str(tmp_path)])])
    code = f"""
    async () => {{
      await codemode.fs.write({{ path: "{tmp_path}/out.txt", content: "hi" }});
      return await codemode.fs.read({{ path: "{tmp_path}/out.txt" }});
    }}
    """
    event = await executor.execute(code)
    executor.close()
    assert isinstance(event, RunCompleted)
    assert event.result == "hi"


async def test_fs_blocked_path(tmp_path):
    executor = Executor(capabilities=[FsCapability(allowed_paths=[str(tmp_path)])])
    event = await executor.execute(
        'async () => codemode.fs.read({ path: "/etc/passwd" })'
    )
    executor.close()
    assert isinstance(event, RunFailed)
    assert "not within allowed" in event.error


async def test_fs_path_traversal_blocked(tmp_path):
    executor = Executor(capabilities=[FsCapability(allowed_paths=[str(tmp_path)])])
    event = await executor.execute(
        f'async () => codemode.fs.read({{ path: "{tmp_path}/../etc/passwd" }})'
    )
    executor.close()
    assert isinstance(event, RunFailed)
    assert "not within allowed" in event.error


async def test_http_fetch_allowed_host():
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.headers = {"content-type": "application/json"}
    mock_response.text = '{"ok": true}'

    executor = Executor(
        capabilities=[HttpCapability(allowed_hosts=["api.example.com"])]
    )
    code = 'async () => codemode.http.fetch({ url: "https://api.example.com/data" })'

    with patch("httpx.AsyncClient.request", new=AsyncMock(return_value=mock_response)):
        event = await executor.execute(code)
    executor.close()

    assert isinstance(event, RunCompleted)
    assert event.result["status"] == 200
    assert event.result["body"] == '{"ok": true}'


async def test_http_fetch_blocked_host():
    executor = Executor(
        capabilities=[HttpCapability(allowed_hosts=["api.example.com"])]
    )
    event = await executor.execute(
        'async () => codemode.http.fetch({ url: "https://evil.com/data" })'
    )
    executor.close()
    assert isinstance(event, RunFailed)
    assert "not allowed" in event.error


async def test_http_fetch_unrestricted():
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.headers = {}
    mock_response.text = "ok"

    executor = Executor(capabilities=[HttpCapability()])
    code = 'async () => codemode.http.fetch({ url: "https://any.com/" })'

    with patch("httpx.AsyncClient.request", new=AsyncMock(return_value=mock_response)):
        event = await executor.execute(code)
    executor.close()

    assert isinstance(event, RunCompleted)
    assert event.result["status"] == 200
