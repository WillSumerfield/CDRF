"""Read and write `.cdrf` files (SPEC §2): JSON in, schema-checked, decoded to `model.CDRF`; and back."""
from __future__ import annotations

import json
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Union

from .model import CDRF, decode, encode

SCHEMA = Path(__file__).parent / "schema" / "cdrf.schema.json"


class Problem(str):
    """One failure: a message, with `pointer` the JSON Pointer (RFC 6901) of the offending value."""

    def __new__(cls, pointer: str, message: str):
        self = super().__new__(cls, f"{pointer or '/'}: {message}")
        self.pointer, self.message = pointer, message
        return self


class ValidationError(ValueError):
    """A file that breaks the schema or the rules of the spec. `problems` lists every failure found."""

    def __init__(self, problems: list[Problem]):
        super().__init__("\n".join(problems))
        self.problems = problems


def pointer(*parts) -> str:
    """A JSON Pointer from path parts, escaping `~` and `/`."""
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


@lru_cache(maxsize=1)
def _validator():
    import jsonschema
    schema = json.loads(SCHEMA.read_text())
    return jsonschema.Draft202012Validator(schema)


def schema_problems(data) -> list[Problem]:
    """Every schema failure of parsed JSON `data`, deepest first within each branch."""
    out = []
    for e in sorted(_validator().iter_errors(data), key=lambda e: list(e.absolute_path)):
        best = e
        while best.context:  # oneOf/anyOf: report the branch that got furthest
            best = max(best.context, key=lambda c: len(c.absolute_path))
        out.append(Problem(pointer(*best.absolute_path), best.message))
    return out


def read(source: Union[str, Path, dict], schema: bool = True) -> CDRF:
    """Read a `.cdrf` document.

    - `source`: a path, JSON text, or already-parsed JSON. A path sets `CDRF.base` to its directory.
    - `schema`: check `source` against the JSON schema. Pass `False` only for JSON a program built itself; the
      first check imports `jsonschema`, which can take a second.

    Raises `ValidationError` when `schema` is set and the JSON breaks the schema. Semantic rules are checked by
    `validate`.
    """
    base = None
    if isinstance(source, dict):
        data = source
    else:
        text = source
        if isinstance(source, Path) or (isinstance(source, str) and not source.lstrip().startswith("{")):
            path = Path(source)
            text, base = path.read_text(encoding="utf-8"), path.resolve().parent
        data = json.loads(text)
    problems = schema_problems(data) if schema else []
    if problems:
        raise ValidationError(problems)
    doc = decode(CDRF, data)
    return doc if base is None else CDRF(doc.cdrf, doc.meta, doc.space, doc.graphs, base)


def _dump(v, indent: int) -> str:
    if not v or not isinstance(v, (dict, list)) or (
            isinstance(v, list) and not any(isinstance(i, (dict, list)) for i in v)):
        return json.dumps(v, ensure_ascii=False)
    pad, inner = " " * indent, " " * (indent + 2)
    if isinstance(v, list):
        return "[\n" + ",\n".join(inner + _dump(i, indent + 2) for i in v) + "\n" + pad + "]"
    items = [f"{inner}{json.dumps(k, ensure_ascii=False)}: {_dump(i, indent + 2)}" for k, i in v.items()]
    return "{\n" + ",\n".join(items) + "\n" + pad + "}"


def write(doc: CDRF) -> str:
    """`doc` as JSON text: 2-space indent, arrays of scalars on one line, fields in spec order."""
    return _dump(encode(doc), 0) + "\n"


def save(doc: CDRF, path: Union[str, Path]) -> None:
    """Write `doc` to `path`, and copy its space's assets from `doc.base` beside it (same relative paths), so the
    folder is whole on its own; a copy already there is overwritten."""
    path = Path(path)
    path.write_text(write(doc), encoding="utf-8")
    if doc.base is None or doc.space is None or not doc.space.assets:
        return
    src, dst = Path(doc.base).resolve(), path.resolve().parent
    if src == dst:
        return
    for rel in doc.space.assets:
        to = dst / rel
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / rel, to)
