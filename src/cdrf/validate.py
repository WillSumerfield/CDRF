"""The rules of SPEC §10.1 the schema can't express: a space's own validity, then a graph's (via `resolve`)."""
from __future__ import annotations

import itertools
from pathlib import Path
from typing import Iterable

from .files import Problem, ValidationError, pointer
from .model import Document, Edge
from .resolve import (Report, Resolver, _Ev, _port_matches, _resolve, domain_problem, feature_values, params_scope,
                      sha256_file)
from .space import Registry, load

_COMBOS = 256  # pattern combinations evaluated per edge type at defaults


def _feature_problems(reg: Registry, rep: Report) -> None:
    for ctx in reg.ctxs:
        s = ctx.space
        visible = {l for q in [*reg.parameters, *reg.groups, *reg.trees] if (l := ctx.local(q)) is not None}
        for name, f in (s.parameters or {}).items():
            if f.type not in ("group", "tree") and (m := domain_problem(f, f.value if f.fixed else f.default)):
                rep.add(ctx.where + pointer("parameters", name), m)
        for kind in ("node_types", "edge_types", "hyperedge_types"):
            for tname, t in (getattr(s, kind) or {}).items():
                for name, f in (t.features or {}).items():
                    w = ctx.where + pointer(kind, tname, "features", name)
                    if name in visible:
                        rep.add(w, f"feature {name!r} shadows the parameter of that name")
                    if (f.type == "anchor") != (name == "anchor") or (name == "anchor" and kind != "node_types"):
                        rep.add(w, "only a node type's feature `anchor` has type anchor, and it must")
                    if (m := domain_problem(f, f.value if f.fixed else f.default)) is not None:
                        rep.add(w, m)


def _asset_problems(reg: Registry, rep: Report) -> None:
    for ctx in reg.ctxs:
        for path, h in (ctx.space.assets or {}).items():
            w = ctx.where + pointer("assets", path)
            if ctx.base is None:
                continue  # read from text: nothing to check against
            p = Path(ctx.base) / path
            if not p.is_file():
                rep.add(w, f"asset {path!r} not found")
            elif "sha256:" + sha256_file(p) != h:
                rep.add(w, f"asset {path!r} has a different sha256")


def space_problems(reg: Registry) -> list[Problem]:
    """Every problem with a loaded space (SPEC §10.1, last paragraph). Expressions are evaluated at defaults:
    unknown names and type mismatches count, arithmetic failures don't."""
    rep = Report(space_mode=True)
    rep.problems.extend(reg.problems)
    _asset_problems(reg, rep)
    _feature_problems(reg, rep)
    params = {q: f.value if f.fixed else f.default for q, (f, _) in reg.parameters.items()}
    R = Resolver(reg, params, rep)
    for q in reg.materials:
        R.material(q)

    for q, (g, ctx) in reg.groups.items():
        if not any(reg.quiet_match(ctx, g.value, k) for k in ("node", "edge", "hyperedge")):
            rep.add(ctx.where + pointer("parameters", ctx.local(q)), f"group {ctx.local(q)!r} matches nothing")

    def tree_names(node):
        yield node[0]
        for child in node[1:]:
            if child is not None:
                yield from tree_names(child)

    for q, (t, ctx) in reg.trees.items():
        for name in sorted(set(tree_names(t.value))):
            if ctx.q(name) not in reg.node_types:
                rep.add(ctx.where + pointer("parameters", ctx.local(q)), f"tree {ctx.local(q)!r}: no node type {name!r}")

    defaults: dict = {}

    def fake(q):
        if q not in defaults:
            nt = reg.node_types[q][0]
            feats = feature_values(nt.features, None, None, None, "")
            defaults[q] = R.node(q, q, feats)
            af = (nt.features or {}).get("anchor")
            if af is not None and isinstance(af.values, dict):
                for opt, a in af.values.items():
                    if a is not None:
                        nctx = reg.node_types[q][1]
                        ev = _Ev({**params_scope(nctx, params), **feats}, rep,
                                 R.where(nctx, "node_types", nctx.local(q)))
                        R.anchor(ev, defaults[q], opt, a, ("features", "anchor", "values", opt))
        return defaults[q]

    for q in reg.node_types:
        fake(q)

    edge_examples: dict = {}
    for q, (et, ctx) in reg.edge_types.items():
        w = ctx.where + pointer("edge_types", ctx.local(q))
        parents = sorted(reg.match(ctx, et.parent, "node", w + "/parent"))
        children = sorted(reg.match(ctx, et.child, "node", w + "/child"))
        pports = {p: [x for x in fake(p).ports if _port_matches(et.parent_port, x, "out")] for p in parents}
        cports = {c: [x for x in fake(c).ports if _port_matches(et.child_port, x, "in")] for c in children}
        if parents and not any(pports.values()):
            rep.add(w + "/parent_port", f"no parent type has a port matching {et.parent_port or 'out'!r}")
        if children and not any(cports.values()):
            rep.add(w + "/child_port", f"no child type has a port matching {et.child_port or 'in'!r}")
        feats = feature_values(et.features, None, None, None, "")
        combos = [(p, c) for p, c in itertools.product(parents, children) if pports[p] and cports[c]]
        for p, c in combos[:_COMBOS]:
            pn, cn = fake(p), fake(c)
            if et.where is not None:
                scope = {**{l: v for x, v in params.items() if (l := ctx.local(x)) is not None}, **feats,
                         **{f"parent.{k}": v for k, v in pn.features.items()},
                         **{f"child.{k}": v for k, v in cn.features.items()}}
                _Ev(scope, rep, w, f"with parent {p}, child {c}: ").bare(et.where, ("where",))
            e = Edge(q, p, c, pports[p][0], cports[c][0])
            r = R.edge(q, e, pn, cn, feats, f"with parent {p}, child {c}: ")
            edge_examples.setdefault(q, r)

    for q, (ht, ctx) in reg.hyperedge_types.items():
        w = ctx.where + pointer("hyperedge_types", ctx.local(q))
        members, nodes, edges = {}, {}, {}
        for role, m in ht.members.items():
            if m.node is not None:
                got = sorted(reg.match(ctx, m.node, "node", w + pointer("members", role, "node")))
                if got:
                    nodes[role] = fake(got[0])
                    members[role] = role
                    nodes[role] = type(nodes[role])(**{**vars(nodes[role]), "id": role})
            else:
                got = sorted(reg.match(ctx, m.edge, "edge", w + pointer("members", role, "edge")))
                if got and got[0] in edge_examples:
                    edges[role] = type(edge_examples[got[0]])(**{**vars(edge_examples[got[0]]), "id": role})
                    members[role] = role
        if len(members) == len(ht.members):
            feats = feature_values(ht.features, None, None, None, "")
            R.hyperedge(q, q, members, feats, nodes, edges)

    for ctx in reg.ctxs:
        col = ctx.space.collision
        for name, g in ((col.groups if col else None) or {}).items():
            for x in g.collides_with:
                if x not in ("world", "default") and ctx.q(x) not in reg.collision_groups:
                    rep.add(ctx.where + pointer("collision", "groups", name), f"unknown collision group {x!r}")
        for i, pair in enumerate((col.exclude if col else None) or []):
            for k, p in enumerate(pair):
                reg.match(ctx, p, "node", ctx.where + pointer("collision", "exclude", i, k))
        rep.problems.extend(p for p in reg.problems if p not in rep.problems)
        for i, c in enumerate(ctx.space.constraints or []):
            cw = ctx.where + pointer("constraints", i)
            scope = {l: v for x, v in params.items() if (l := ctx.local(x)) is not None}
            if c.node_type is not None:
                q = ctx.q(c.node_type)
                if q not in reg.node_types:
                    rep.add(cw + "/node_type", f"no node type {c.node_type!r}")
                    continue
                scope.update(fake(q).features)
            _Ev(scope, rep, cw).bare(c.expr, ("expr",))
    return rep.problems


def validate(doc: Document, search: Iterable = ()) -> list[Problem]:
    """Every problem with `doc`: its space's (if it has one), then its graph's (if it has one and its space is
    valid). Empty when valid.

    - `search`: directories to look in for spaces by name and hash.
    """
    probs = []
    if doc.space is not None:
        probs = space_problems(load(doc.space, doc.base, search))
        if probs:
            return probs
    if doc.graph is not None:
        _, probs = _resolve(doc, search, check_space=doc.space is None)
    return probs


def check(doc: Document, search: Iterable = ()) -> None:
    """Raise `ValidationError` unless `doc` is valid."""
    probs = validate(doc, search)
    if probs:
        raise ValidationError(probs)
