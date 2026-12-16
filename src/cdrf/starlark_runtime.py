"""Restricted Starlark execution, independent of CDRF graph adaptation.

Only caller-supplied values, callbacks and hash-verified modules are visible.
Limits are cooperative safeguards for trusted authors, not process isolation.
The binding exposes cancellation and stack limits, but no heap limit; a single
native operation can allocate memory before the next cancellation checkpoint.
"""
from __future__ import annotations

import hashlib
import ast
import math
import time
from dataclasses import dataclass
from functools import lru_cache
from types import MappingProxyType
from typing import Any, Callable, Mapping
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar

import starlark as sl


PROFILE = "cdrf-starlark-1/starlark-pyo3-2026.1.3"
_GLOBALS = sl.Globals.extended_by([sl.LibraryExtension.StructType])
_STDLIB = Path(__file__).with_name("stdlib.star").read_bytes()


class StarlarkError(ValueError):
    """An asset, language, evaluation or resource failure, retaining source diagnostics."""

    def __init__(self, message: str, kind: str = "evaluation"):
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class Limits:
    """Application-owned limits, shared by nested calls in one execution.

    Work is measured in cancellation checkpoints, approximately 1000 bytecode
    instructions each. It is not a stable language-level instruction count.
    """

    seconds: float = 5.0
    checkpoints: int = 10_000
    stack: int = 64
    source_bytes: int = 1_000_000
    modules: int = 128

    def __post_init__(self):
        if not math.isfinite(self.seconds) or self.seconds <= 0:
            raise ValueError("seconds must be finite and positive")
        for name in ("checkpoints", "stack", "source_bytes", "modules"):
            if type(getattr(self, name)) is not int or getattr(self, name) <= 0:
                raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True)
class ModuleSource:
    """Exact UTF-8 bytes obtained by the host asset loader, with their SHA-256 pin."""

    source: bytes
    hash: str
    filename: str

    def text(self, limit: int) -> str:
        if len(self.source) > limit:
            raise StarlarkError(f"{self.filename}: module exceeds source size limit", "resource")
        actual = "sha256:" + hashlib.sha256(self.source).hexdigest()
        if self.hash != actual:
            raise StarlarkError(f"{self.filename}: module hash mismatch (expected {self.hash}, got {actual})", "asset")
        try:
            return self.source.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise StarlarkError(f"{self.filename}: module must be UTF-8", "asset") from exc


_EXECUTION_OPTIONS = ContextVar("cdrf_execution_options", default=(Limits(), None))


@contextmanager
def evaluation_limits(limits: Limits = Limits(), cancelled: Callable[[], bool] | None = None):
    """Set application limits/cancellation for CDRF calls in this thread or async context."""
    token = _EXECUTION_OPTIONS.set((limits, cancelled))
    try:
        yield
    finally:
        _EXECUTION_OPTIONS.reset(token)


@lru_cache(maxsize=1024)
def _parse(filename: str, source: str):
    try:
        parsed = sl.parse(filename, source, sl.Dialect.standard())
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Constant) and isinstance(node.value, float) and not math.isfinite(node.value):
                raise StarlarkError(f"{filename}:{node.lineno}: nonfinite numeric literal", "math")
        return parsed
    except sl.StarlarkError as exc:
        raise StarlarkError(str(exc), "syntax") from exc


@lru_cache(maxsize=1024)
def _compile(filename: str, source: str):
    # The binding serializes nonfinite floats as null. Validate inside
    # Starlark before crossing that boundary, including nested values.
    # Definitions retain their original source lines; the final result
    # expression gains a preceding load line.
    _parse(filename, source)
    host_ast = ast.parse(source)
    final_load = (host_ast.body and isinstance(host_ast.body[-1], ast.Expr)
                  and isinstance(host_ast.body[-1].value, ast.Call)
                  and isinstance(host_ast.body[-1].value.func, ast.Name)
                  and host_ast.body[-1].value.func.id == "load")
    if host_ast.body and isinstance(host_ast.body[-1], ast.Expr) and not final_load:
        last = host_ast.body[-1]
        lines = source.splitlines(keepends=True)
        offset = sum(len(line) for line in lines[:last.lineno - 1]) + last.col_offset
        expression = source[offset:]
        source = source[:offset] + 'load("cdrf", _cdrf_checked="checked")\n_cdrf_checked(' + expression + '\n)'
    return _parse(filename, source)


def _sum(values):
    value = sum(values)
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("result is not a finite number")
    return value


def _clamp(value, low, high):
    if low > high:
        raise ValueError("clamp lower bound exceeds upper bound")
    return min(max(value, low), high)


_MATH = {name: getattr(math, name) for name in (
    "sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sqrt", "floor", "ceil", "exp", "log",
)}
_MATH.update(pow=math.pow, clamp=_clamp, sum=_sum)


class Execution:
    """One shared budget and module namespace, owned by one graph evaluation.

    Nested lazy callbacks may evaluate against new modules in this execution.
    A callback must never read or re-enter the mutable Starlark module currently
    being evaluated. Frozen modules are cached only within this execution, so
    graph callbacks cannot accidentally leak across graph rows.
    """

    def __init__(self, modules: Mapping[str, ModuleSource] | None = None,
                 limits: Limits | None = None, cancelled: Callable[[], bool] | None = None):
        configured_limits, configured_cancelled = _EXECUTION_OPTIONS.get()
        limits = configured_limits if limits is None else limits
        cancelled = configured_cancelled if cancelled is None else cancelled
        self.limits = limits
        sources = {"cdrf": ModuleSource(_STDLIB, "sha256:" + hashlib.sha256(_STDLIB).hexdigest(), "cdrf/stdlib.star")}
        sources.update(modules or {})
        self.modules = MappingProxyType(sources)
        if len(self.modules) > limits.modules:
            raise StarlarkError("declared module count exceeds limit", "resource")
        self.cancelled = cancelled
        self.remaining_seconds = limits.seconds
        self._active_since = None
        self._depth = 0
        self.checkpoints = 0
        self._loaded = {}
        self._loading = []
        self._loader_error = None
        self._callback_error = None
        self.options = sl.EvalOptions(check_cancelled=self._check, max_callstack_size=limits.stack)
        self.loader = sl.FileLoader(self._load_boundary)

    def _load_boundary(self, name):
        # FileLoader serializes Python exceptions into Starlark diagnostics.
        # Keep the typed cause separately, rather than parsing its error text.
        try:
            return self._load(name)
        except StarlarkError as exc:
            self._loader_error = exc
            raise

    def _error(self, exc):
        cause = self._loader_error or self._callback_error
        self._loader_error = self._callback_error = None
        return StarlarkError(str(exc), cause.kind if cause else "evaluation")

    def _callback(self, callback):
        def invoke(*args, **kwargs):
            try:
                return callback(*args, **kwargs)
            except ValueError as exc:
                if hasattr(exc, "kind"):
                    self._callback_error = StarlarkError(str(exc), exc.kind)
                raise
        return invoke

    def _check(self):
        self.checkpoints += 1
        if self.cancelled is not None and self.cancelled():
            raise StarlarkError("Starlark evaluation cancelled", "cancelled")
        if self.checkpoints > self.limits.checkpoints:
            raise StarlarkError("Starlark evaluation exceeded work limit", "resource")
        if self._active_since is not None and time.monotonic() - self._active_since > self.remaining_seconds:
            raise StarlarkError("Starlark evaluation exceeded time limit", "resource")
        return False

    def _load(self, name):
        self._check()
        if name in self._loading:
            raise StarlarkError("module import cycle: " + " -> ".join([*self._loading, name]), "dependency")
        if name in self._loaded:
            return self._loaded[name]
        if name not in self.modules:
            raise StarlarkError(f"undeclared Starlark module {name!r}", "asset")
        entry = self.modules[name]
        source = entry.text(self.limits.source_bytes)
        self._loading.append(name)
        try:
            _, module = self._evaluate(source, entry.filename, {}, {})
            frozen = module.freeze()
            self._loaded[name] = frozen
            return frozen
        finally:
            self._loading.pop()

    def _evaluate(self, source, filename, bindings, callbacks):
        if self._depth == 0:
            self._active_since = time.monotonic()
        self._depth += 1
        try:
            return self._run(source, filename, bindings, callbacks)
        finally:
            self._depth -= 1
            if self._depth == 0:
                self.remaining_seconds -= time.monotonic() - self._active_since
                self._active_since = None

    def _run(self, source, filename, bindings, callbacks):
        self._check()
        if len(source.encode("utf-8")) > self.limits.source_bytes:
            raise StarlarkError(f"{filename}: source exceeds size limit", "resource")
        module = sl.Module()
        module["pi"] = math.pi
        for name, callback in _MATH.items():
            module.add_callable(name, callback)
        for name, value in bindings.items():
            module[name] = value
        for name, callback in callbacks.items():
            module.add_callable(name, self._callback(callback))
        try:
            parsed = _compile(filename, source)
            value = sl.eval_with(self.options, module, parsed, _GLOBALS, self.loader).value
            self._check()
            return value, module
        except sl.StarlarkError as exc:
            raise self._error(exc) from exc

    def evaluate(self, source: str, bindings: Mapping[str, Any] | None = None,
                 callbacks: Mapping[str, Callable] | None = None, filename: str = "<expression>"):
        """Evaluate source with explicit capabilities; results must cross the JSON value boundary."""
        return self._evaluate(source, filename, bindings or {}, callbacks or {})[0]

    def call(self, module: str, function: str, *args, **kwargs):
        """Call an exported function in a declared, verified module."""
        self._check()
        return self.evaluate(f'load({module!r}, _cdrf_called={function!r})\n_cdrf_called(*_cdrf_args, **_cdrf_kwargs)',
                             {"_cdrf_args": list(args), "_cdrf_kwargs": kwargs})
