"""Capability, loading, numerical and cancellation contracts of the runtime adapter."""
import hashlib

import pytest

from cdrf.starlark_runtime import Execution, Limits, ModuleSource, StarlarkError


def module(source, filename="rules.star"):
    data = source.encode("utf-8")
    return ModuleSource(data, "sha256:" + hashlib.sha256(data).hexdigest(), filename)


def test_float_math_and_starlark_semantics():
    assert Execution().evaluate("[10 / 4, sin(pi / 2), pow(2, 3), True and not False]") == [2.5, 1, 8, True]
    with pytest.raises(StarlarkError, match="Parse error") as error:
        Execution().evaluate("2 ** 3")
    assert error.value.kind == "syntax"


def test_lazy_graph_read_can_resolve_nested_formula():
    execution = Execution()
    reads = []

    def read(identifier, name):
        reads.append((identifier, name))
        return execution.evaluate("scale * 2", {"scale": 1.25})

    assert execution.evaluate('''
def node(identifier):
    return struct(id=identifier, feature=lambda name: read(identifier, name))
graph = struct(nodes=lambda: [node("a"), node("b")])
[n.feature("cost") for n in graph.nodes()]
''', callbacks={"read": read}) == [2.5, 2.5]
    assert reads == [("a", "cost"), ("b", "cost")]


def test_transitive_declared_imports_and_function_calls():
    execution = Execution({
        "maths": module("def twice(x):\n    return x * 2\n", "maths.star"),
        "rules": module('load("maths", "twice")\ndef cost(x):\n    return twice(x) + 1\n'),
    })
    assert execution.call("rules", "cost", 2.5) == 6
    assert execution.evaluate('load("rules", "cost")\ncost(4)') == 9


def test_hash_verifies_exact_bytes_including_newlines():
    pinned = module("x = 1\n")
    bad = ModuleSource(b"x = 1\r\n", pinned.hash, pinned.filename)
    with pytest.raises(StarlarkError, match="hash mismatch") as error:
        Execution({"rules": bad}).evaluate('load("rules", "x")\nx')
    assert error.value.kind == "asset"


def test_import_cycles_have_dependency_chain():
    execution = Execution({
        "a": module('load("b", "y")\nx = y\n', "a.star"),
        "b": module('load("a", "x")\ny = x\n', "b.star"),
    })
    with pytest.raises(StarlarkError, match="a -> b -> a") as error:
        execution.evaluate('load("a", "x")\nx')
    assert error.value.kind == "dependency"


@pytest.mark.parametrize("source", ['load("/etc/passwd", "x")', 'load("../other.star", "x")'])
def test_arbitrary_loads_are_rejected(source):
    with pytest.raises(StarlarkError, match="undeclared"):
        Execution().evaluate(source)


@pytest.mark.parametrize("source", ['open("/tmp/file")', '__import__("os")', 'print("hello")'])
def test_no_implicit_host_capabilities(source):
    with pytest.raises(StarlarkError, match="not found"):
        Execution().evaluate(source)


def test_work_limit_interrupts_long_comprehension():
    with pytest.raises(StarlarkError, match="work limit") as error:
        Execution(limits=Limits(checkpoints=3)).evaluate("[x for x in range(100000000)]")
    assert error.value.kind == "resource"


def test_explicit_cancellation():
    with pytest.raises(StarlarkError, match="cancelled") as error:
        Execution(cancelled=lambda: True).evaluate("1")
    assert error.value.kind == "cancelled"


def test_source_limits_and_utf8():
    with pytest.raises(StarlarkError, match="source exceeds"):
        Execution(limits=Limits(source_bytes=3)).evaluate("'abcd'")
    invalid = b"\xff"
    bad = ModuleSource(invalid, "sha256:" + hashlib.sha256(invalid).hexdigest(), "bad.star")
    with pytest.raises(StarlarkError, match="UTF-8"):
        Execution({"bad": bad}).call("bad", "f")


def test_errors_retain_source_and_stack():
    execution = Execution({"rules": module("def bad():\n    return 1 / 0\n")})
    with pytest.raises(StarlarkError) as error:
        execution.call("rules", "bad")
    assert "rules.star:2" in str(error.value)
    assert "division by zero" in str(error.value)


def test_readonly_frozen_module_does_not_leak_between_executions():
    modules = {"rules": module("values = [1]\ndef mutate():\n    values.append(2)\n")}
    for _ in range(2):
        with pytest.raises(StarlarkError, match="[Ff]rozen|[Ii]mmutable"):
            Execution(modules).call("rules", "mutate")


@pytest.mark.parametrize("source", ['1e309', '[1e308 * 1e308]', '{"value": float("nan")}', 'sum([1e308, 1e308])'])
def test_nonfinite_results_never_silently_become_json_null(source):
    with pytest.raises((StarlarkError, ValueError), match="finite"):
        Execution().evaluate(source)


def test_frozen_function_results_are_checked_before_json_conversion():
    execution = Execution({"rules": module("def overflow():\n    return [1e308 * 1e308]\n")})
    with pytest.raises(StarlarkError, match="finite"):
        execution.call("rules", "overflow")


def test_bounded_recursion_can_terminate_and_stack_overflow_fails():
    execution = Execution({"rules": module("def count(n):\n    return 0 if n == 0 else 1 + count(n - 1)\n")})
    assert execution.call("rules", "count", 5) == 5
    with pytest.raises(StarlarkError, match="stack overflow"):
        execution.call("rules", "count", 10000)


def test_time_budget_counts_active_execution_not_idle_graph_work(monkeypatch):
    import cdrf.starlark_runtime as runtime
    current = [0.0]
    monkeypatch.setattr(runtime.time, "monotonic", lambda: current[0])
    execution = Execution(limits=Limits(seconds=1))
    assert execution.evaluate("1") == 1
    current[0] = 100.0  # unrelated mesh/geometry work between formulas
    assert execution.evaluate("2") == 2
    def slow_callback():
        current[0] += 2
        return 3
    with pytest.raises(StarlarkError, match="time limit"):
        execution.evaluate("slow()", callbacks={"slow": slow_callback})
