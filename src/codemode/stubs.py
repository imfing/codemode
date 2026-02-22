"""TypeScript declaration generation for codemode host functions."""

from __future__ import annotations

import inspect
import types
from typing import Any, Callable, Union, get_args, get_origin

from .executor import Capability, HostFn, _is_kwargs_style


def _py_to_ts(annotation: Any) -> str:
    if (
        annotation
        in (
            inspect.Signature.empty,
            inspect.Parameter.empty,
        )
        or annotation is Any
    ):
        return "any"
    if annotation is None or annotation is type(None):
        return "null"
    if annotation is str:
        return "string"
    if annotation in (int, float):
        return "number"
    if annotation is bool:
        return "boolean"

    origin = get_origin(annotation)
    args = get_args(annotation)

    if origin in (Union, types.UnionType):
        non_none = [arg for arg in args if arg is not type(None)]
        if len(non_none) == 1 and len(non_none) != len(args):
            return f"{_py_to_ts(non_none[0])} | null"
        return " | ".join(_py_to_ts(arg) for arg in args) if args else "any"

    if origin is list:
        item = _py_to_ts(args[0]) if args else "any"
        return f"{item}[]"

    if origin is dict:
        if len(args) == 2 and args[0] is str:
            return f"Record<string, {_py_to_ts(args[1])}>"
        return "Record<string, any>"

    return "any"


def first_doc_line(value: object) -> str | None:
    """Return the first non-empty docstring line, or *None*."""
    doc = inspect.getdoc(value)
    if not doc:
        return None
    line = doc.splitlines()[0].strip()
    return line or None


def _fn_stub(name: str, fn: Callable[..., Any], indent: str) -> list[str]:
    lines: list[str] = []

    doc_line = first_doc_line(fn)
    if doc_line:
        # Ensure trailing period for JSDoc consistency.
        if not doc_line.endswith("."):
            doc_line += "."
        escaped = doc_line.replace("*/", "* /")
        lines.append(f"{indent}/** {escaped} */")

    try:
        sig = inspect.signature(fn, eval_str=True)
    except (TypeError, ValueError):
        lines.append(f"{indent}{name}(args: Record<string, any>): Promise<any>;")
        return lines

    ret = sig.return_annotation
    # Top-level `-> None` maps to `void`, while `_py_to_ts` keeps `None` as
    # `null` for union members (e.g. `str | None` -> `string | null`).
    ret_ts = "void" if ret in (None, type(None)) else _py_to_ts(ret)

    if _is_kwargs_style(fn):
        params = list(sig.parameters.values())
        if any(param.kind != inspect.Parameter.KEYWORD_ONLY for param in params):
            args_type = "Record<string, any>"
        else:
            fields = ", ".join(
                (
                    f"{param.name}"
                    f"{'?' if param.default is not inspect.Parameter.empty else ''}: "
                    f"{_py_to_ts(param.annotation)}"
                )
                for param in params
            )
            args_type = "{}" if not fields else f"{{ {fields} }}"
    else:
        args_type = "Record<string, any>"

    lines.append(f"{indent}{name}(args: {args_type}): Promise<{ret_ts}>;")
    return lines


def generate_stubs(
    capabilities: list[Capability],
    flat_fns: dict[str, HostFn] | None = None,
) -> str:
    """Generate a TypeScript ``declare const codemode`` declaration block."""
    lines = ["declare const codemode: {"]

    for cap in capabilities:
        desc = getattr(cap, "description", None)
        if desc is None:
            desc = getattr(type(cap), "description", None)
        if desc:
            lines.append(f"  /** {str(desc).replace('*/', '* /')} */")
        lines.append(f"  {cap.namespace}: {{")
        exports = cap.exports()
        for fn_name in sorted(exports):
            lines.extend(_fn_stub(fn_name, exports[fn_name], indent="    "))
        lines.append("  };")

    for fn_name in sorted(flat_fns or {}):
        lines.extend(_fn_stub(fn_name, (flat_fns or {})[fn_name], indent="  "))

    lines.append("};")
    return "\n".join(lines)
