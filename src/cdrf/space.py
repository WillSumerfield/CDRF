"""A space with its imports loaded (SPEC §4.1): every type under one qualified name, patterns (§3.4), scopes.

Names are qualified relative to the root space: a local type is `Name`, an imported one `alias.Name`, one imported
by an import `alias.inner.Name`. Each element remembers the space (`Ctx`) it was declared in, whose own names it
reads.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional, Union

from . import expr as X
from .files import Problem, pointer, read
from .model import CDRF, EdgeType, Feature, HyperedgeType, NodeType, Space, SpaceRef, encode


@dataclass
class Ctx:
    """One space in the import tree: `prefix` qualifies its names, `where` prefixes its JSON Pointers, `base` is
    the directory its assets resolve against."""
    space: Space
    prefix: str
    where: str
    base: Optional[Path]
    graphs: Optional[dict] = None

    def q(self, name: str) -> str:
        """`name` as written in this space, qualified from the root."""
        return self.prefix + name

    def local(self, qual: str) -> Optional[str]:
        """`qual` as this space writes it, or `None` when it isn't visible here."""
        return qual[len(self.prefix):] if qual.startswith(self.prefix) else None

    def asset_base(self, path: str) -> Optional[Path]:
        origin = (self.space.asset_sources or {}).get(path)
        digest = (self.space.assets or {}).get(path)
        if digest is None:
            digest = next((module.hash for module in (self.space.modules or {}).values() if module.path == path), None)
        return origin[1] if origin is not None and origin[0] == digest else self.base


@dataclass
class Registry:
    """The root space and its imports, flattened. `problems` collects load-time failures."""
    root: Ctx
    hash: str = ""
    node_types: dict[str, tuple[NodeType, Ctx]] = field(default_factory=dict)
    edge_types: dict[str, tuple[EdgeType, Ctx]] = field(default_factory=dict)
    hyperedge_types: dict[str, tuple[HyperedgeType, Ctx]] = field(default_factory=dict)
    materials: dict[str, tuple] = field(default_factory=dict)
    parameters: dict[str, tuple[Feature, Ctx]] = field(default_factory=dict)
    groups: dict[str, tuple[Feature, Ctx]] = field(default_factory=dict)
    references: dict[str, tuple[Feature, Ctx]] = field(default_factory=dict)
    collision_groups: dict[str, tuple] = field(default_factory=dict)
    ctxs: list[Ctx] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    _reads: Optional[dict] = None

    # --- patterns -------------------------------------------------------------------------------------------

    def match(self, ctx: Ctx, pattern: Union[str, list], kind: str, where: str, _stack=()) -> set[str]:
        """Qualified names of `kind` (`node`, `edge` or `hyperedge`) that `pattern`, written in `ctx`, matches.

        A pattern that matches nothing, an unknown group or a group cycle is recorded as a problem at `where`.
        """
        pats = pattern if isinstance(pattern, list) else [pattern]
        table = {"node": self.node_types, "edge": self.edge_types, "hyperedge": self.hyperedge_types}[kind]
        out: set[str] = set()
        for p in pats:
            got: set[str] = set()
            if p.startswith("@"):
                g = ctx.q(p[1:])
                if g in _stack:
                    self.problems.append(Problem(where, f"group cycle through @{p[1:]}"))
                    continue
                if g not in self.groups:
                    self.problems.append(Problem(where, f"unknown group {p!r}"))
                    continue
                feat, gctx = self.groups[g]
                got = self.match(gctx, feat.value, kind, where, _stack + (g,))
            elif p.startswith("#"):
                tag = ctx.q(p[1:])
                got = {q for q, (t, owner) in table.items()
                       if any(owner.q(name) == tag for name in t.tags or ())}
            elif p.startswith("re:"):
                rx = re.compile(p[3:])
                got = {q for q in table if (l := ctx.local(q)) is not None and rx.fullmatch(l)}
            elif ctx.q(p) in table:
                got = {ctx.q(p)}
            if not got:
                self.problems.append(Problem(where, f"pattern {p!r} matches no {kind} type"))
            out |= got
        return out

    def quiet_match(self, ctx: Ctx, pattern, kind: str) -> set[str]:
        """`match` recording only group failures (the space check reports empty matches once)."""
        n = len(self.problems)
        out = self.match(ctx, pattern, kind, "")
        self.problems[n:] = [p for p in self.problems[n:] if "matches no" not in p and p not in self.problems[:n]]
        return out

    # --- reads and user features ----------------------------------------------------------------------------

    def reads(self) -> dict[tuple[str, str], set[str]]:
        """`{(kind, qualified type): feature names some expression reads}`, kind `node`, `edge` or `hyperedge`."""
        if self._reads is not None:
            return self._reads
        out: dict[tuple[str, str], set[str]] = {}

        def add(kind, quals, name):
            for q in quals:
                out.setdefault((kind, q), set()).add(name)

        def names_in(v) -> set[str]:
            found = set()
            for s in _strings(v):
                try:
                    found |= X.field_names(s)
                except X.ExprError:
                    pass
            return found

        def bare(text) -> set[str]:
            try:
                return X.names(X.parse(text))
            except X.ExprError:
                return set()

        for q, (nt, ctx) in self.node_types.items():
            body = {k: v for k, v in encode(nt).items() if k != "features"}
            anchors = (nt.features or {}).get("anchor")
            if anchors is not None and isinstance(anchors.values, dict):
                body["anchor"] = encode(anchors.values)
            add("node", [q], "anchor")
            for n in names_in(body):
                add("node", [q], n)
        for q, (et, ctx) in self.edge_types.items():
            parents = self.quiet_match(ctx, et.parent, "node")
            children = self.quiet_match(ctx, et.child, "node")
            found = names_in({k: v for k, v in encode(et).items() if k not in ("features", "where")})
            if et.where:
                found |= bare(et.where)
            for n in found:
                role, _, f = n.partition(".")
                if f and role == "parent":
                    add("node", parents, f)
                elif f and role == "child":
                    add("node", children, f)
                else:
                    add("edge", [q], n)
        for q, (ht, ctx) in self.hyperedge_types.items():
            for n in names_in({k: v for k, v in encode(ht).items() if k != "features"}):
                roles = [role for role in ht.members if n.startswith(role + ".")]
                if not roles:
                    add("hyperedge", [q], n)
                else:
                    for role in roles:
                        m, f = ht.members[role], n[len(role) + 1:]
                        kind, pattern = ("node", m.node) if m.node is not None else ("edge", m.edge)
                        add(kind, self.quiet_match(ctx, pattern, kind), f)
        for ctx in self.ctxs:
            for c in ctx.space.constraints or []:
                if c.expr is not None and c.node_type is not None:
                    for n in bare(c.expr):
                        add("node", [ctx.q(c.node_type)], n)
        self._reads = out
        return out

    def user_features(self, kind: str, qual: str, features: Optional[dict]) -> set[str]:
        """Features read by neither expressions nor the spec, excluding simulator features."""
        read_ = self.reads().get((kind, qual), set())
        return {f for f in features or {} if f not in read_ and not f.startswith(("mujoco.", "vsim.", "urdf."))}


def _strings(v) -> Iterable[str]:
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for i in v.values():
            yield from _strings(i)
    elif isinstance(v, list):
        for i in v:
            yield from _strings(i)


def find_space(ref: SpaceRef, base: Optional[Path], search: Iterable[Path]) -> Optional[CDRF]:
    """The document holding the space `ref` names: by `ref.path` (relative to `base`), else the first `.cdrf`
    under `search` with that name and hash."""
    from .hashing import space_hash
    search = tuple(search)
    if ref.path is not None:
        p = (base or Path.cwd()) / ref.path
        if p.is_file():
            return read(p, search=search)
    for d in search:
        for p in sorted(Path(d).rglob("*.cdrf")):
            try:
                doc = read(p, search=search)
            except Exception:
                continue
            if doc.space is not None and doc.space.name == ref.name and space_hash(doc.space) == ref.hash:
                return doc
    return None


_LOADED: dict[tuple, tuple[Space, Registry]] = {}


def load(space: Space, base: Optional[Path], search: Iterable[Path] = ()) -> Registry:
    """Flatten `space` and its imports into a `Registry`; failures go to `Registry.problems`.

    Remembered per space object, base and search path, so resolving many graphs of one space loads it once (an
    imported file edited on disk meanwhile is not re-read). Treat the registry as read-only.
    """
    search = [Path(s) for s in search]
    key = (id(space), base, tuple(search))
    hit = _LOADED.get(key)
    if hit is not None and hit[0] is space:
        return hit[1]
    reg = _load(space, base, search)
    if len(_LOADED) >= 64:
        _LOADED.clear()
    _LOADED[key] = (space, reg)
    return reg


def _load(space: Space, base: Optional[Path], search: list) -> Registry:
    from .hashing import space_hash
    reg = Registry(Ctx(space, "", "/space", base))
    reg.hash = space_hash(space)

    def add(ctx: Ctx, stack: tuple):
        reg.ctxs.append(ctx)
        s = ctx.space
        aliases = {name.split(".")[0] for name in s.imports or {}}
        for attr in ("parameters", "node_types", "edge_types", "hyperedge_types", "materials"):
            for name in getattr(s, attr) or {}:
                if name.split(".")[0] in aliases:
                    reg.problems.append(Problem(ctx.where + pointer(attr, name),
                                                f"local name {name!r} collides with an import namespace"))
        for name, ref in (s.imports or {}).items():
            where = ctx.where + pointer("imports", name)
            if (ref.name, ref.hash) in stack:
                reg.problems.append(Problem(where, f"import cycle through {ref.name!r}"))
                continue
            doc = find_space(ref, ctx.base, search)
            if doc is None or doc.space is None:
                reg.problems.append(Problem(where, f"space {ref.name!r} {ref.hash} not found"))
                continue
            if doc.space.name != ref.name:
                reg.problems.append(Problem(where + "/name", f"space names {doc.space.name!r}, not {ref.name!r}"))
                continue
            got = space_hash(doc.space)
            if got != ref.hash:
                reg.problems.append(Problem(where, f"space {ref.name!r} hashes to {got}, not {ref.hash}"))
                continue
            add(Ctx(doc.space, ctx.q(name + "."), f"{ctx.prefix}{name}:/space", doc.base, doc.graphs),
                stack + ((ref.name, ref.hash),))
        for attr, table in (("node_types", reg.node_types), ("edge_types", reg.edge_types),
                            ("hyperedge_types", reg.hyperedge_types), ("materials", reg.materials)):
            for name, v in (getattr(s, attr) or {}).items():
                table[ctx.q(name)] = (v, ctx)
        for name, p in (s.parameters or {}).items():
            {"group": reg.groups, "node_type": reg.references, "graph": reg.references}.get(p.type, reg.parameters)[ctx.q(name)] = (p, ctx)
        for name, g in ((s.collision.groups if s.collision else None) or {}).items():
            reg.collision_groups[ctx.q(name)] = (g, ctx)

    add(reg.root, ((space.name, reg.hash),))
    return reg
