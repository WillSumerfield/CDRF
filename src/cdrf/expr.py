"""Starlark expressions and JSON interpolation, with scalar-isolated batches.

Python's AST is used only to collect static name reads for editor/search hints.
All execution and language syntax validation belong to the Starlark runtime.
"""
from __future__ import annotations

import ast
import functools
import math
from dataclasses import dataclass
from typing import Any, Mapping

from .starlark_runtime import Execution, StarlarkError, _parse


class ExprError(ValueError):
    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class Expression:
    source: str


@functools.lru_cache(maxsize=8192)
def parse(text: str) -> Expression:
    """Validate one Starlark expression, never a statement or embedded program."""
    try:
        # Wrapping in a return rejects statements while allowing multiline expressions.
        _parse("<expression>", "def _cdrf_expr():\n    return (" + text + "\n    )\n")
    except StarlarkError as exc:
        raise ExprError(str(exc), exc.kind) from exc
    return Expression(text)


_CALLS = set("abs all any bool dict enumerate fail float getattr hasattr hash int len list max min range repr reversed sorted str struct tuple type zip".split())
_CALLS |= set("sin cos tan asin acos atan atan2 sqrt floor ceil exp log pow clamp sum distinct average".split())


def names(tree: Expression) -> set[str]:
    """Conservative static free reads; dynamic graph/module reads are resolved at runtime."""
    found = set()
    class Reads(ast.NodeVisitor):
        bound = set()
        def visit_Name(self, node):
            if isinstance(node.ctx, ast.Load) and node.id not in self.bound and node.id != "pi":
                found.add(node.id)
        def visit_Attribute(self, node):
            parts, root = [], node
            while isinstance(root, ast.Attribute):
                parts.append(root.attr)
                root = root.value
            if isinstance(root, ast.Name):
                if root.id not in self.bound:
                    found.add(".".join([root.id, *reversed(parts)]))
            else:
                self.visit(root)
        def visit_Call(self, node):
            if not isinstance(node.func, ast.Name) or node.func.id not in _CALLS:
                self.visit(node.func)
            for arg in node.args:
                self.visit(arg)
            for arg in node.keywords:
                self.visit(arg.value)
        def visit_Lambda(self, node):
            before = self.bound
            self.bound = self.bound | {a.arg for a in node.args.args}
            self.visit(node.body)
            self.bound = before
        def comprehension(self, node):
            before = self.bound
            self.bound = self.bound.copy()
            for gen in node.generators:
                self.visit(gen.iter)
                self.bound |= {n.id for n in ast.walk(gen.target) if isinstance(n, ast.Name)}
                for cond in gen.ifs:
                    self.visit(cond)
            if isinstance(node, ast.DictComp):
                self.visit(node.key)
                self.visit(node.value)
            else:
                self.visit(node.elt)
            self.bound = before
        visit_ListComp = comprehension
        visit_DictComp = comprehension
    try:
        Reads().visit(ast.parse(tree.source, mode="eval"))
    except SyntaxError:
        # Starlark remains authoritative. Never use the host AST to execute code.
        pass
    return found


_NAMESPACE = '''load("cdrf", "distinct", "average", "result", "violation")
def _cdrf_namespace(value):
    if type(value) == "dict":
        return struct(**{k: _cdrf_namespace(v) for k, v in value.items()})
    return value
'''


def scope_source(scope: Mapping[str, Any]):
    nested = {}
    for name, value in scope.items():
        parts = name.split(".")
        target = nested
        for part in parts[:-1]:
            child = target.setdefault(part, {})
            if not isinstance(child, dict):
                raise ExprError(f"scope name collision at {name!r}", "name")
            target = child
        if parts[-1] in target and isinstance(target[parts[-1]], dict):
            raise ExprError(f"scope name collision at {name!r}", "name")
        target[parts[-1]] = value.item() if hasattr(value, "item") else value
    if any(not name.isidentifier() or name.startswith("_cdrf_") for name in nested):
        raise ExprError("invalid or reserved expression scope name", "name")
    source = _NAMESPACE + "\n".join(f'{name} = _cdrf_namespace(_cdrf_scope[{name!r}])' for name in nested) + "\n"
    return source, {"_cdrf_scope": nested}


def evaluate(tree: Expression, scope: Mapping[str, Any], text: str = "<expr>"):
    context = scope.get("__cdrf_context__")
    try:
        if context is not None:
            if not callable(getattr(context, "evaluate", None)):
                raise ExprError("reserved expression context name", "name")
            return context.evaluate(tree.source, {k: v for k, v in scope.items() if k != "__cdrf_context__"})
        source, bindings = scope_source(scope)
        result = Execution().evaluate(source + "(" + tree.source + "\n)", bindings, filename=text)
        if isinstance(result, float) and not math.isfinite(result):
            raise ExprError("expression result is not a finite number", "math")
        return result
    except StarlarkError as exc:
        kind = exc.kind
        if kind == "evaluation":
            message = str(exc)
            kind = "name" if "not found" in message or "has no attribute" in message else "math" if any(
                p in message for p in ("division by zero", "math domain", "range error", "overflow", "finite number", "nonfinite")) else "type"
        raise ExprError(str(exc), kind) from exc
    except (ArithmeticError, ValueError, TypeError) as exc:
        if isinstance(exc, ExprError):
            raise
        raise ExprError(str(exc), "math" if isinstance(exc, (ArithmeticError, ValueError)) else "type") from exc


def number_text(v: float) -> str:
    if isinstance(v, int) or (v.is_integer() and abs(v) < 1e21):
        return str(int(v))
    r = repr(v)
    if "e" in r:
        m, e = r.split("e")
        r = f"{m}e{'+' if not e.startswith('-') else '-'}{e.lstrip('+-').lstrip('0') or '0'}"
    return r


def is_expr(v) -> bool:
    return isinstance(v, str) and "${" in v


def fields(text):
    """Yield interpolation spans, honoring nested dictionaries and quoted braces."""
    pos = 0
    while (start := text.find("${", pos)) >= 0:
        depth, quote, escaped, i = 1, None, False, start + 2
        while i < len(text):
            char = text[i]
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif text.startswith(quote, i):
                    i += len(quote) - 1
                    quote = None
            elif char in "\"'":
                quote = char * 3 if text.startswith(char * 3, i) else char
                i += len(quote) - 1
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if depth:
            raise ExprError("unterminated ${...} interpolation", "syntax")
        yield start, i + 1, text[start + 2:i]
        pos = i + 1


def value(v, scope: Mapping[str, Any]):
    if not is_expr(v):
        return v
    pieces, pos = [], 0
    for start, end, source in fields(v):
        result = evaluate(parse(source), scope, source)
        if start == 0 and end == len(v):
            return result
        if not isinstance(result, (str, int, float, bool)):
            raise ExprError("interpolation requires a string, number or bool", "type")
        rendered = ("true" if result else "false") if isinstance(result, bool) else number_text(result) if isinstance(result, (int, float)) else result
        pieces.extend((v[pos:start], rendered))
        pos = end
    return "".join([*pieces, v[pos:]])


def field_names(v) -> set[str]:
    return set().union(*(names(parse(source)) for _, _, source in fields(v))) if is_expr(v) else set()


def _is_col(v):
    return hasattr(v, "dtype") and getattr(v, "ndim", 0) == 1


def row_scope(scope, index):
    return {k: (v[index].item() if hasattr(v[index], "item") else v[index]) if _is_col(v) else v for k, v in scope.items()}


def evaluate_many(tree, scope: Mapping[str, Any], n: int, text: str = "<expr>"):
    import numpy as np
    values, errors = [], {}
    for index in range(n):
        try:
            values.append(evaluate(tree, row_scope(scope, index), text))
        except ExprError as exc:
            errors[index] = exc
            values.append(0.0)
    return np.array(values, dtype=object), errors


def value_many(v, scope: Mapping[str, Any], n: int):
    import numpy as np
    if not is_expr(v):
        return v, {}
    values, errors = [], {}
    for index in range(n):
        try:
            values.append(value(v, row_scope(scope, index)))
        except ExprError as exc:
            errors[index] = exc
            values.append("")
    return np.array(values, dtype=object), errors
