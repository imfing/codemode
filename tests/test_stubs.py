from typing import Any

from codemode import FsCapability, generate_stubs
from codemode.executor import HostFn


class _CalcCapability:
    namespace = "calc"
    description = "Basic arithmetic"

    def exports(self) -> dict[str, HostFn]:
        return {"add": self._add, "subtract": self._subtract}

    async def _add(self, *, a: int, b: int) -> int:
        """Add two integers."""
        return a + b

    async def _subtract(self, *, a: int, b: int) -> int:
        """Subtract b from a."""
        return a - b


def test_generate_stubs_outer_shape():
    stubs = generate_stubs([])
    assert stubs.startswith("declare const codemode: {")
    assert stubs.strip().endswith("};")


def test_namespace_block_appears():
    stubs = generate_stubs([_CalcCapability()])
    assert "calc: {" in stubs


def test_capability_description_becomes_jsdoc():
    stubs = generate_stubs([_CalcCapability()])
    assert "/** Basic arithmetic */" in stubs


def test_function_docstring_becomes_jsdoc():
    stubs = generate_stubs([_CalcCapability()])
    assert "/** Add two integers. */" in stubs


def test_typed_fn_args_object():
    stubs = generate_stubs([_CalcCapability()])
    assert "add(args: { a: number, b: number }): Promise<number>;" in stubs


def test_subtract_present():
    stubs = generate_stubs([_CalcCapability()])
    assert "subtract(args: { a: number, b: number }): Promise<number>;" in stubs


def test_flat_fn_typed_style():
    async def ping(*, message: str) -> str:
        """Echo a message."""
        return message

    stubs = generate_stubs([], flat_fns={"ping": ping})
    assert "/** Echo a message. */" in stubs
    assert "ping(args: { message: string }): Promise<string>;" in stubs


def test_flat_fn_dict_style_fallback():
    async def legacy(args: dict) -> Any:
        return args

    stubs = generate_stubs([], flat_fns={"legacy": legacy})
    assert "legacy(args: Record<string, any>): Promise<any>;" in stubs


def test_mixed_signature_falls_back_to_dict_style():
    async def mixed(a: int, *, b: int) -> int:
        return a + b

    stubs = generate_stubs([], flat_fns={"mixed": mixed})
    assert "mixed(args: Record<string, any>): Promise<number>;" in stubs
    assert "mixed(args: { a: number, b: number })" not in stubs


def test_optional_param_has_question_mark():
    async def greet(*, name: str, title: str | None = None) -> str:
        return f"Hello {name} {title or ''}".strip()

    stubs = generate_stubs([], flat_fns={"greet": greet})
    assert "title?" in stubs


def test_return_none_maps_to_void():
    async def noop(*, x: int) -> None:
        _ = x

    stubs = generate_stubs([], flat_fns={"noop": noop})
    assert "Promise<void>" in stubs


def test_container_and_union_type_mapping():
    async def summarize(*, tags: list[str]) -> str | None:
        return ",".join(tags) if tags else None

    stubs = generate_stubs([], flat_fns={"summarize": summarize})
    assert "tags: string[]" in stubs
    assert "Promise<string | null>" in stubs


def test_builtin_fs_capability_stubs():
    import tempfile

    cap = FsCapability(allowed_paths=[tempfile.gettempdir()])
    stubs = generate_stubs([cap])
    assert "fs: {" in stubs
    assert "read(args: { path: string }): Promise<string>;" in stubs
    assert "write(args: { path: string, content: string }): Promise<void>;" in stubs
