import math

import pytest

from cdrf import expr as X


def ev(text, **scope):
    return X.evaluate(X.parse(text), scope, text)


@pytest.mark.parametrize("text, want", [
    ("1 + 2 * 3", 7.0), ("(1 + 2) * 3", 9.0), ('pow(2.0, pow(3.0, 2.0))', 512.0), ('(-pow(2.0, 2.0))', -4.0), ("10 / 4", 2.5),
    ("pi", math.pi), ("clamp(5, 0, 1)", 1.0), ("max(1, 3, 2)", 3.0), ("atan2(1, 1)", math.pi / 4),
    ('((1.0 < 2.0) and (2.0 < 3.0))', True), ('((not (1.0 < 2.0)) or False)', False), ("('a' if (1.0 == 1.0) else 'b')", "a"),
    ("('x' != 'y')", True), ('(True == False)', False), ('(1.0 if (1.0 > 2.0) else (3.0 if (2.0 > 1.0) else 4.0))', 3.0),
])
def test_grammar(text, want):
    assert ev(text) == want


def test_names_dotted_and_qualified():
    scope = {"len": 0.1, "parent.r": 2.0, "acme.scale": 3.0, "mujoco.solref": 0.02}
    assert ev("len * parent.r + acme.scale", **scope) == pytest.approx(3.2)
    assert X.names(X.parse("len * parent.r + acme.scale")) == {"len", "parent.r", "acme.scale"}


def test_short_circuit_skips_the_untaken_branch():
    assert ev('False and 1 / 0 > 0') is False
    assert ev('True or 1 / 0 > 0') is True
    assert ev('1 if 1 > 0 else 1 / 0') == 1


@pytest.mark.parametrize("text, kind", [
    ("1 +", "syntax"), ("__import__('os')", "name"), ("a.b.c", "name"), ("1 < 2 < 3", "syntax"),
    ("sin(1, 2)", "type"), ("x", "name"), ("'a' + 1", "type"),
    ("1 / 0", "math"), ("sqrt(-1)", "math"), ('pow(9.0, pow(9.0, 9.0))', "math"),
])
def test_errors_have_a_kind(text, kind):
    with pytest.raises(X.ExprError) as e:
        ev(text)
    assert e.value.kind == kind


def test_native_starlark_truthiness_comparison_and_collections():
    assert ev("1 and True") is True
    assert ev("2 if 1 else 3") == 2
    assert ev("'a' < 'b'") is True
    assert ev("1 == 'a'") is False
    assert X.value('${{"brace": "}"}["brace"]}', {}) == "}"
    assert ev("sum([x * x for x in range(4)])") == 14


def test_undefined_names_fail_even_in_untaken_branches():
    with pytest.raises(X.ExprError, match="not found"):
        ev("False and missing")


def test_value_whole_field_and_rendered_text():
    assert X.value("${2 * n}", {"n": 3}) == 6.0
    assert X.value("meshes/link${n}.obj", {"n": 3}) == "meshes/link3.obj"
    assert X.value("r${x}", {"x": 0.5}) == "r0.5"
    assert X.value("${'a' == m}", {"m": "a"}) is True
    assert X.value(0.25, {}) == 0.25 and X.value("plain", {}) == "plain"
