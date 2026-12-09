"""The expression language of SPEC §3.1: a hand-written parser over a whitelist grammar, never host `eval`."""
from __future__ import annotations

import math
import functools
import re
from typing import Any, Callable, Mapping

FUNCTIONS: dict[str, Callable] = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "atan2": math.atan2, "sqrt": math.sqrt, "abs": abs, "min": min, "max": max,
    "clamp": lambda x, lo, hi: min(max(x, lo), hi),
}
ARITY = {"atan2": (2, 2), "clamp": (3, 3), "min": (1, None), "max": (1, None)}
CONSTANTS = {"pi": math.pi, "true": True, "false": False}
FIELD = re.compile(r"\$\{([^}]*)\}")
_TOKEN = re.compile(r"\s*(?:(?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)|(?P<str>'[^']*')"
                    r"|(?P<name>[A-Za-z_][A-Za-z0-9_]*(?:[.:][A-Za-z_][A-Za-z0-9_]*)?)"
                    r"|(?P<op>\*\*|==|!=|<=|>=|&&|\|\||[-+*/<>!?:(),]))")


class ExprError(ValueError):
    """An expression that doesn't parse, reads an unknown name, mixes types, or fails to evaluate.

    - `kind`: `syntax`, `name`, `type` or `math`.
    """

    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind


def _tokens(text: str) -> list[tuple[str, str]]:
    out, pos, text = [], 0, text.rstrip()
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise ExprError(f"{text!r}: unexpected {text[pos:].strip()[:10]!r}", "syntax")
        out.append((m.lastgroup, m.group(m.lastgroup)))
        pos = m.end()
    return out


class _Parser:
    def __init__(self, text: str):
        self.text, self.toks, self.i = text, _tokens(text), 0

    def peek(self) -> str:
        return self.toks[self.i][1] if self.i < len(self.toks) else ""

    def take(self, want: str = None) -> tuple[str, str]:
        if self.i >= len(self.toks) or (want is not None and self.toks[self.i][1] != want):
            raise ExprError(f"{self.text!r}: expected {want or 'more'}, got {self.peek() or 'the end'!r}", "syntax")
        self.i += 1
        return self.toks[self.i - 1]

    def expr(self):
        c = self.binary(0)
        if self.peek() == "?":
            self.take()
            a = self.expr()
            self.take(":")
            return ("cond", c, a, self.expr())
        return c

    _LEVELS = [("||",), ("&&",), None, ("==", "!=", "<", "<=", ">", ">="), ("+", "-"), ("*", "/")]

    def binary(self, level: int):
        if level == 2:  # not := "!" not | cmp
            if self.peek() == "!":
                self.take()
                return ("un", "!", self.binary(2))
            return self.binary(3)
        if level == 6:
            return self.unary()
        left = self.binary(level + 1)
        ops = self._LEVELS[level]
        if level == 3:  # one comparison, not chained
            if self.peek() in ops:
                return ("bin", self.take()[1], left, self.binary(4))
            return left
        while self.peek() in ops:
            left = ("bin", self.take()[1], left, self.binary(level + 1))
        return left

    def unary(self):
        if self.peek() == "-":
            self.take()
            return ("un", "-", self.unary())
        a = self.atom()
        if self.peek() == "**":
            self.take()
            return ("bin", "**", a, self.unary())
        return a

    def atom(self):
        kind, tok = self.take()
        if kind == "num":
            return ("lit", float(tok))
        if kind == "str":
            return ("lit", tok[1:-1])
        if tok == "(":
            e = self.expr()
            self.take(")")
            return e
        if kind != "name":
            raise ExprError(f"{self.text!r}: unexpected {tok!r}", "syntax")
        if tok in FUNCTIONS:
            self.take("(")
            args = [self.expr()]
            while self.peek() == ",":
                self.take()
                args.append(self.expr())
            self.take(")")
            lo, hi = ARITY.get(tok, (1, 1))
            if len(args) < lo or (hi is not None and len(args) > hi):
                raise ExprError(f"{self.text!r}: {tok} takes {lo if hi == lo else f'{lo}+'} arguments, got "
                                f"{len(args)}", "syntax")
            return ("call", tok, args)
        if tok in CONSTANTS:
            return ("lit", CONSTANTS[tok])
        return ("name", tok)


@functools.lru_cache(maxsize=8192)
def parse(text: str):
    """Parse one expression (the text inside `${}`, or a bare `where`/constraint). Returns the tree, which is
    shared between calls: never mutate it.

    Raises `ExprError` (`syntax`) for anything outside the grammar.
    """
    p = _Parser(text)
    tree = p.expr()
    if p.i != len(p.toks):
        raise ExprError(f"{text!r}: unexpected {p.peek()!r}", "syntax")
    return tree


def names(tree) -> set[str]:
    """Every name `tree` reads: `x`, `role.x` or `alias:x`, each as one string."""
    if tree[0] == "name":
        return {tree[1]}
    if tree[0] == "lit":
        return set()
    if tree[0] == "call":
        return set().union(*(names(a) for a in tree[2]))
    return set().union(*(names(a) for a in tree[1:] if isinstance(a, tuple)))


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


_ARITH = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: a / b,
          "**": lambda a, b: a ** b}
_ORDER = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}


def evaluate(tree, scope: Mapping[str, Any], text: str = "<expr>"):
    """Evaluate a tree from `parse` against `scope` (`{name: value}`). Returns a number, bool or string.

    Raises `ExprError` (`name`, `type` or `math`).
    """
    def bad(msg: str, kind: str = "type"):
        raise ExprError(f"{text!r}: {msg}", kind)

    def ev(n):
        op = n[0]
        if op == "lit":
            return n[1]
        if op == "name":
            if n[1] not in scope:
                bad(f"unknown name {n[1]!r}", "name")
            return scope[n[1]]
        if op == "cond":
            c = ev(n[1])
            if not isinstance(c, bool):
                bad("a condition must be a bool")
            return ev(n[2]) if c else ev(n[3])
        if op == "un":
            v = ev(n[2])
            if n[1] == "!":
                if not isinstance(v, bool):
                    bad("`!` needs a bool")
                return not v
            if not _num(v):
                bad("`-` needs a number")
            return -v
        if op == "call":
            args = [ev(a) for a in n[2]]
            if not all(_num(a) for a in args):
                bad(f"{n[1]} needs numbers")
            try:
                return float(FUNCTIONS[n[1]](*args))
            except (ArithmeticError, ValueError) as e:
                bad(str(e), "math")
        o = n[1]
        if o in ("&&", "||"):
            a = ev(n[2])
            if not isinstance(a, bool):
                bad(f"`{o}` needs bools")
            if (o == "&&" and not a) or (o == "||" and a):
                return a
            b = ev(n[3])
            if not isinstance(b, bool):
                bad(f"`{o}` needs bools")
            return b
        a, b = ev(n[2]), ev(n[3])
        if o in ("==", "!="):
            same = (_num(a) and _num(b)) or (type(a) is type(b) and isinstance(a, (bool, str)))
            if not same:
                bad(f"`{o}` compares two numbers, bools or strings")
            return (a == b) == (o == "==")
        if not (_num(a) and _num(b)):
            bad(f"`{o}` needs numbers")
        if o in _ORDER:
            return _ORDER[o](a, b)
        try:
            v = _ARITH[o](float(a), float(b))
        except (ArithmeticError, ValueError) as e:
            bad(str(e), "math")
        if isinstance(v, complex) or math.isnan(v) or math.isinf(v):
            bad("result is not a finite number", "math")
        return v

    return ev(tree)


def number_text(v: float) -> str:
    """A number as ECMAScript writes it (integral values without `.0`), for `${}` inside strings."""
    if isinstance(v, int) or (v.is_integer() and abs(v) < 1e21):
        return str(int(v))
    r = repr(v)
    if "e" in r:
        m, e = r.split("e")
        r = f"{m}e{'+' if not e.startswith('-') else '-'}{e.lstrip('+-').lstrip('0') or '0'}"
    return r


def is_expr(v) -> bool:
    """Whether a field value is an expression string."""
    return isinstance(v, str) and "${" in v


def value(v, scope: Mapping[str, Any]):
    """A field's value: a literal as is; `${e}` alone → e's value; `${}` inside text → the rendered string.

    Raises `ExprError`.
    """
    if not is_expr(v):
        return v
    m = FIELD.fullmatch(v)
    if m:
        return evaluate(parse(m.group(1)), scope, m.group(1))

    def one(m: re.Match) -> str:
        r = evaluate(parse(m.group(1)), scope, m.group(1))
        return number_text(r) if _num(r) else ("true" if r else "false") if isinstance(r, bool) else r

    return FIELD.sub(one, v)


def field_names(v) -> set[str]:
    """Every name the `${}` fields of a string read (empty for a literal). Raises `ExprError` (`syntax`)."""
    if not is_expr(v):
        return set()
    return set().union(*(names(parse(e)) for e in FIELD.findall(v)))


# --- batched evaluation --------------------------------------------------------------------------------------

class _Mixed(Exception):
    """A value mixes types across rows; the caller falls back to one row at a time."""


def _kind(a) -> str:
    """`num`, `bool`, `str` or `mixed` for a column."""
    k = a.dtype.kind
    if k == "b":
        return "bool"
    if k in "fiu":
        return "num"
    if k in "US":
        return "str"
    raise _Mixed


_NP_FUNCTIONS = None


def _np_functions():
    global _NP_FUNCTIONS
    if _NP_FUNCTIONS is None:
        import numpy as np
        _NP_FUNCTIONS = {
            "sin": np.sin, "cos": np.cos, "tan": np.tan, "asin": np.arcsin, "acos": np.arccos, "atan": np.arctan,
            "atan2": np.arctan2, "sqrt": np.sqrt, "abs": np.abs,
            "min": lambda *a: functools.reduce(np.minimum, a), "max": lambda *a: functools.reduce(np.maximum, a),
            "clamp": lambda x, lo, hi: np.minimum(np.maximum(x, lo), hi)}
    return _NP_FUNCTIONS


class Batch:
    """The rows of one batched evaluation: `n` rows, the first error of each failing row in `errors`."""

    def __init__(self, n: int, text: str):
        self.n, self.text = n, text
        self.errors: dict[int, ExprError] = {}

    def fail(self, rows, msg: str, kind: str) -> None:
        for r in rows:
            if int(r) not in self.errors:
                self.errors[int(r)] = ExprError(f"{self.text!r}: {msg}", kind)


def evaluate_many(tree, scope: Mapping[str, Any], n: int, text: str = "<expr>"):
    """Evaluate a tree from `parse` for `n` rows at once.

    - `scope`: `{name: value}`, each value a numpy column of `n` rows or one value for every row.

    Returns `(values, errors)`: a numpy column, and `{row: ExprError}` for the rows that failed (their values are
    meaningless). Matches `evaluate` row by row; a branch not taken is not evaluated for that row.
    """
    import numpy as np
    b = Batch(n, text)
    rows = np.arange(n)
    try:
        out = _ev_many(tree, scope, rows, b)
    except _Mixed:
        return _rowwise(tree, scope, n, text)
    return out, b.errors


def _rowwise(tree, scope, n, text):
    import numpy as np
    vals, errs = [], {}
    for i in range(n):
        try:
            vals.append(evaluate(tree, {k: (v[i].item() if _is_col(v) else v) for k, v in scope.items()}, text))
        except ExprError as e:
            errs[i] = e
            vals.append(0.0)
    return np.array(vals, dtype=object) if len({type(v) for v in vals}) > 1 else np.array(vals), errs


def _is_col(v) -> bool:
    return hasattr(v, "dtype") and getattr(v, "ndim", 0) == 1


def _col(v, rows):
    """`v` (a column or one value) at `rows`, as a column."""
    import numpy as np
    if _is_col(v):
        return v[rows]
    if isinstance(v, (str, bool, int, float)):
        return np.full(len(rows), v)
    if hasattr(v, "dtype"):  # a numpy scalar
        return np.full(len(rows), v.item())
    raise _Mixed


def _ev_many(n, scope, rows, b: Batch):
    import numpy as np
    op = n[0]
    if op == "lit":
        return np.full(len(rows), n[1])
    if op == "name":
        if n[1] not in scope:
            b.fail(rows, f"unknown name {n[1]!r}", "name")
            return np.zeros(len(rows))
        return _col(scope[n[1]], rows)
    if op == "cond":
        c = _ev_many(n[1], scope, rows, b)
        if _kind(c) != "bool":
            b.fail(rows, "a condition must be a bool", "type")
            return np.zeros(len(rows))
        if c.all():
            return _ev_many(n[2], scope, rows, b)
        if not c.any():
            return _ev_many(n[3], scope, rows, b)
        x = _ev_many(n[2], scope, rows[c], b)
        y = _ev_many(n[3], scope, rows[~c], b)
        if _kind(x) != _kind(y):
            raise _Mixed
        out = np.empty(len(rows), dtype=np.result_type(x, y))
        out[c], out[~c] = x, y
        return out
    if op == "un":
        v = _ev_many(n[2], scope, rows, b)
        if n[1] == "!":
            if _kind(v) != "bool":
                b.fail(rows, "`!` needs a bool", "type")
                return np.zeros(len(rows), dtype=bool)
            return ~v
        if _kind(v) != "num":
            b.fail(rows, "`-` needs a number", "type")
            return np.zeros(len(rows))
        return -v.astype(float)
    if op == "call":
        args = [_ev_many(a, scope, rows, b) for a in n[2]]
        if not all(_kind(a) == "num" for a in args):
            b.fail(rows, f"{n[1]} needs numbers", "type")
            return np.zeros(len(rows))
        args = [a.astype(float) for a in args]
        with np.errstate(all="ignore"):
            v = _np_functions()[n[1]](*args)
        bad = ~np.isfinite(v)
        if bad.any():
            b.fail(rows[bad], "math domain error", "math")
        return v
    o = n[1]
    if o in ("&&", "||"):
        a = _ev_many(n[2], scope, rows, b)
        if _kind(a) != "bool":
            b.fail(rows, f"`{o}` needs bools", "type")
            return np.zeros(len(rows), dtype=bool)
        need = a if o == "&&" else ~a  # rows whose result is b's value
        out = a.copy()
        if need.any():
            y = _ev_many(n[3], scope, rows[need], b)
            if _kind(y) != "bool":
                b.fail(rows[need], f"`{o}` needs bools", "type")
            else:
                out[need] = y
        return out
    x, y = _ev_many(n[2], scope, rows, b), _ev_many(n[3], scope, rows, b)
    kx, ky = _kind(x), _kind(y)
    if o in ("==", "!="):
        if kx != ky:
            b.fail(rows, f"`{o}` compares two numbers, bools or strings", "type")
            return np.zeros(len(rows), dtype=bool)
        return (x == y) if o == "==" else (x != y)
    if kx != "num" or ky != "num":
        b.fail(rows, f"`{o}` needs numbers", "type")
        return np.zeros(len(rows), dtype=bool if o in _ORDER else float)
    x, y = x.astype(float), y.astype(float)
    if o in _ORDER:
        return _ORDER[o](x, y)
    with np.errstate(all="ignore"):
        v = _ARITH[o](x, y)
    if o == "/" and (zero := y == 0).any():
        b.fail(rows[zero], "float division by zero", "math")
    bad = ~np.isfinite(v)
    if bad.any():
        b.fail(rows[bad], "result is not a finite number", "math")
    return v


def value_many(v, scope: Mapping[str, Any], n: int):
    """`value` for `n` rows: a literal comes back as is (one value for every row); an expression as
    `(column, {row: ExprError})`, or as a column of strings for `${}` inside text.

    Returns `(value, errors)`.
    """
    import numpy as np
    if not is_expr(v):
        return v, {}
    m = FIELD.fullmatch(v)
    if m:
        return evaluate_many(parse(m.group(1)), scope, n, m.group(1))
    out, errs = [], {}
    for i in range(n):
        try:
            out.append(value(v, {k: (c[i].item() if _is_col(c) else c) for k, c in scope.items()}))
        except ExprError as e:
            errs[i] = e
            out.append("")
    return np.array(out), errs
