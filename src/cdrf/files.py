"""Read and write `.cdrf` files (SPEC §2): JSON in, schema-checked, decoded to `model.CDRF`; and back."""
from __future__ import annotations

import json
import dataclasses
import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Union

from .model import CDRF, NamedMap, VERSION, decode, encode

SCHEMA = Path(__file__).parent / "schema" / "cdrf.schema.json"


class Problem(str):
    """One failure: a message, with `pointer` the JSON Pointer (RFC 6901) of the offending value."""

    def __new__(cls, pointer: str, message: str, details=None):
        self = super().__new__(cls, f"{pointer or '/'}: {message}")
        self.pointer, self.message = pointer, message
        self.details = details
        return self


class ValidationError(ValueError):
    """A file that breaks the schema or the rules of the spec. `problems` lists every failure found."""

    def __init__(self, problems: list[Problem]):
        super().__init__("\n".join(problems))
        self.problems = problems


def pointer(*parts) -> str:
    """A JSON Pointer from path parts, escaping `~` and `/`."""
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def source_problems(doc: CDRF, problems) -> list[Problem]:
    """Point semantic failures into the input's namespace containers, preserving direct full-path keys."""
    out = []
    for problem in problems:
        if not problem.pointer.startswith("/"):
            out.append(problem)
            continue
        value, path = doc, []
        for part in problem.pointer[1:].split("/"):
            name = part.replace("~1", "/").replace("~0", "~")
            if isinstance(value, NamedMap) and name in value:
                path.extend(value.paths.get(name, (name,)))
            else:
                path.append(name)
            if dataclasses.is_dataclass(value):
                value = getattr(value, name, None)
            elif isinstance(value, dict):
                value = value.get(name)
            elif isinstance(value, list) and name.isdigit() and int(name) < len(value):
                value = value[int(name)]
            else:
                value = None
        out.append(Problem(pointer(*path), problem.message, problem.details))
    return out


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


def read(source: Union[str, Path, dict], schema: bool = True, search=()) -> CDRF:
    """Read a `.cdrf` document.

    - `source`: a path, JSON text, or already-parsed JSON. A path sets `CDRF.base` to its directory.
    - `schema`: check `source` against the JSON schema. Pass `False` only for JSON a program built itself; the
      first check imports `jsonschema`, which can take a second.
    - `search`: directories used to locate a derived Space's source by name and hash.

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
    if data.get("cdrf") != VERSION:
        raise ValidationError([Problem("/cdrf", f"expected CDRF {VERSION}, got {data.get('cdrf')!r}")])
    problems = schema_problems(data) if schema else []
    if problems:
        raise ValidationError(problems)
    asset_sources = None
    if isinstance(data.get("space"), dict) and "extends" in data["space"]:
        from .derive import materialize
        data, asset_sources = materialize(data, base, search)
        problems = schema_problems(data)
        if problems:
            raise ValidationError(problems)
    try:
        doc = decode(CDRF, data)
    except ValueError as error:
        raise ValidationError([Problem("", str(error))]) from error
    if asset_sources:
        from dataclasses import replace
        doc = replace(doc, space=replace(doc.space, asset_sources=asset_sources))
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
    destination = path.resolve().parent
    output = doc
    if doc.space is not None and doc.base is not None and doc.space.imports:
        refs = {name: dataclasses.replace(ref, path=os.path.relpath((doc.base / ref.path).resolve(), destination))
                if ref.path is not None else ref for name, ref in doc.space.imports.items()}
        output = dataclasses.replace(doc, space=dataclasses.replace(doc.space, imports=refs))
    path.write_text(write(output), encoding="utf-8")
    if doc.space is None:
        return
    from .space import Ctx
    ctx, dst = Ctx(doc.space, "", "/space", doc.base), destination
    for rel in dict.fromkeys([*(doc.space.assets or {}), *(m.path for m in (doc.space.modules or {}).values())]):
        origin = ctx.asset_base(rel)
        if origin is None:
            continue
        src = Path(origin).resolve()
        if src == dst:
            continue
        to = dst / rel
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / rel, to)
