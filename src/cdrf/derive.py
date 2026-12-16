"""Materialize derived Spaces: pinned sources, field inheritance and ordered edits to owned declarations."""
from __future__ import annotations

import copy
import os
import re
from contextvars import ContextVar
from dataclasses import replace
from pathlib import Path

from .files import Problem, ValidationError, pointer, schema_problems
from .model import CDRF, VERSION, Space, SpaceRef, decode, encode, flatten_namespaces

_DERIVING = ContextVar("cdrf_deriving", default=())
_COLLECTIONS = {"parameters", "node_types", "edge_types", "hyperedge_types", "materials", "imports"}
_NAMED = _COLLECTIONS | {"features", "ports", "sites", "drives", "members", "groups", "values"}
_KINDS = {"node_types": "node", "edge_types": "edge", "hyperedge_types": "hyperedge"}


def _problem(where, message):
    raise ValidationError([Problem(where, message)])


def _patch(old, changes):
    if not isinstance(changes, dict):
        return copy.deepcopy(changes)
    out = copy.deepcopy(old) if isinstance(old, dict) else {}
    for key, value in changes.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = _patch(out.get(key), value)
    return out


def _fields(value):
    if not isinstance(value, dict):
        return copy.deepcopy(value)
    out = {}
    for key, item in value.items():
        if key in _NAMED and isinstance(item, dict):
            try:
                item = flatten_namespaces(item)
            except ValueError as error:
                _problem("/space/overrides", str(error))
        out[key] = copy.deepcopy(item) if key == "config" else _fields(item)
    return out


def _select(data, target, pattern, table, base, search, where):
    from .space import load
    if target in _KINDS:
        try:
            reg = load(decode(Space, data), base, search)
            before = len(reg.problems)
            selected = reg.match(reg.root, pattern, _KINDS[target], where)
        except (TypeError, KeyError, re.error) as error:
            _problem(where, f"cannot resolve selection against the current declarations: {error}")
        if selected and len(reg.problems) > before:
            raise ValidationError(reg.problems[before:])
        imported = selected - table.keys()
        if imported:
            _problem(where, f"cannot override imported declarations {sorted(imported)}; derive their owning Space first")
    else:
        selected = set()
        for part in pattern if isinstance(pattern, list) else [pattern]:
            if part.startswith("@"):
                _problem(where, "named type groups select types, not this collection")
            if part.startswith("#"):
                _problem(where, "tags select types, not this collection")
            if part.startswith("re:"):
                try:
                    selected.update(name for name in table if re.fullmatch(part[3:], name))
                except re.error as error:
                    _problem(where, f"invalid selection pattern: {error}")
            elif part in table:
                selected.add(part)
    if not selected:
        _problem(where, f"override selection {pattern!r} matches no existing declaration")
    return [name for name in table if name in selected]


def _compose(source: CDRF, fields: dict, base, search=()):
    from .space import Ctx
    data = encode(source.space, namespaces=False)
    old_ctx = Ctx(source.space, "", "/space", source.base)
    inherited = {path: (digest, old_ctx.asset_base(path)) for path, digest in (source.space.assets or {}).items()}
    inherited.update({module.path: (module.hash, old_ctx.asset_base(module.path))
                      for module in (source.space.modules or {}).values()})
    for ref in (data.get("imports") or {}).values():
        if ref.get("path") is not None and source.base is not None:
            ref["path"] = os.path.relpath((source.base / ref["path"]).resolve(), base or Path.cwd())
    changes = _fields({key: value for key, value in fields.items() if key not in ("extends", "overrides")})
    data = _patch(data, changes)
    for i, operation in enumerate(fields.get("overrides") or []):
        where = pointer("space", "overrides", i)
        target = operation["target"]
        if target == "space":
            if "select" in operation or operation.get("remove"):
                _problem(where, "Space-wide overrides set fields without a selector or remove operation")
            data = _patch(data, _fields(operation["set"]))
            continue
        if target not in _COLLECTIONS:
            _problem(where + "/target", f"unsupported override collection {target!r}")
        table = data.setdefault(target, {})
        selected = _select(data, target, operation["select"], table, base, search, where + "/select")
        for name in selected:
            if operation.get("remove"):
                del table[name]
            else:
                table[name] = _patch(table[name], _fields(operation["set"]))
    if "extends" in data or "overrides" in data:
        _problem("/space/overrides", "overrides cannot introduce nested derivation controls")
    problems = schema_problems({"cdrf": VERSION, "space": data})
    if problems:
        raise ValidationError(problems)
    digests = {**(data.get("assets") or {}), **{m["path"]: m["hash"] for m in (data.get("modules") or {}).values()}}
    origins = {path: origin for path, origin in inherited.items()
               if origin[0] == digests.get(path) and origin[1] is not None}
    return data, origins


def materialize(data: dict, base, search=()):
    """A document's effective Space and asset origins; its graphs are never inherited."""
    from .space import find_space
    fields = data["space"]
    ref = decode(SpaceRef, fields["extends"])
    key = ref.name, ref.hash
    stack = _DERIVING.get()
    if key in stack:
        _problem("/space/extends", f"Space derivation cycle through {ref.name!r}")
    token = _DERIVING.set(stack + (key,))
    try:
        source = find_space(ref, base, search)
        if source is None or source.space is None:
            _problem("/space/extends", f"source Space {ref.name!r} {ref.hash} not found")
        if source.space.name != ref.name:
            _problem("/space/extends/name", f"source names {source.space.name!r}, not {ref.name!r}")
        if source.hash != ref.hash:
            _problem("/space/extends/hash", f"source hashes to {source.hash}, not {ref.hash}")
        space, origins = _compose(source, fields, base, search)
        return {**data, "space": space}, origins
    finally:
        _DERIVING.reset(token)


def derive(source: CDRF, name: str, overrides=(), search=(), **fields) -> CDRF:
    """A new document containing a derived Space and no graphs.

    - `source`: the document whose Space is inherited.
    - `name`: the effective Space's name.
    - `overrides`: ordered operations with `target`, `select` and `set` or `remove`.
    - `search`: directories used for imported declarations.
    - `fields`: additional Space declarations, merged by field; lists replace whole lists.

    Returns the materialized document. `validate` checks its references and graph constraints.
    """
    if source.space is None:
        raise ValueError("deriving a Space requires a source Space")
    fields = {**fields, "name": name, "overrides": list(overrides)}
    problems = schema_problems({"cdrf": VERSION, "space": {
        **fields, "extends": {"name": source.space.name, "hash": source.hash}}})
    if problems:
        raise ValidationError(problems)
    space, origins = _compose(source, fields, source.base, search)
    return CDRF(VERSION, space=replace(decode(Space, space), asset_sources=origins or None), base=source.base)
