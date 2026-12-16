"""The rules of SPEC §10.1 the schema can't express: a space's own validity, then a graph's (via `resolve`)."""
from __future__ import annotations

import itertools
import keyword
from pathlib import Path
from typing import Iterable, Optional

from .files import Problem, ValidationError, pointer, source_problems
from .model import CDRF, Edge
from .resolve import (Report, Resolver, _Ev, _port_matches, _resolve_many, domain_problem, feature_values, graph_root, params_scope,
                      sha256_file)
from .space import Registry, load

_COMBOS = 256  # pattern combinations evaluated per edge type at defaults


def _feature_problems(reg: Registry, rep: Report) -> None:
    for ctx in reg.ctxs:
        s = ctx.space
        visible = {l for q in reg.parameters if (l := ctx.local(q)) is not None}
        reserved = {"graph", "measurements", "__cdrf_context__", *(s.modules or {})}
        for name in visible:
            root = name.split(".")[0]
            if root in reserved or root.startswith("_cdrf_") or any(keyword.iskeyword(p) for p in name.split(".")):
                rep.add(ctx.where + pointer("parameters", name), f"reserved expression name {name!r}")
        for name in s.modules or {}:
            if name in {"cdrf", "graph", "measurements", "__cdrf_context__"} or name.startswith("_cdrf_") or keyword.iskeyword(name):
                rep.add(ctx.where + pointer("modules", name), f"reserved module name {name!r}")
        for name, f in (s.parameters or {}).items():
            if f.type not in ("group", "node_type", "graph") and (m := domain_problem(f, f.value if f.fixed else f.default)):
                rep.add(ctx.where + pointer("parameters", name), m)
        for kind in ("node_types", "edge_types", "hyperedge_types"):
            for tname, t in (getattr(s, kind) or {}).items():
                role_names = {}
                roles = {"parent": (t.parent, "node"), "child": (t.child, "node")} if kind == "edge_types" else {
                    role: (member.node if member.node is not None else member.edge,
                           "node" if member.node is not None else "edge")
                    for role, member in t.members.items()} if kind == "hyperedge_types" else {}
                for role, (pattern, target_kind) in roles.items():
                    table = reg.node_types if target_kind == "node" else reg.edge_types
                    for target in reg.quiet_match(ctx, pattern, target_kind):
                        for feature in table[target][0].features or {}:
                            role_names.setdefault(f"{role}.{feature}", set()).add(role)
                for name, owners in role_names.items():
                    if name in visible or name in (t.features or {}) or len(owners) > 1:
                        rep.add(ctx.where + pointer(kind, tname), f"ambiguous expression name {name!r}")
                for name, f in (t.features or {}).items():
                    w = ctx.where + pointer(kind, tname, "features", name)
                    if name.split(".")[0] in reserved or name.startswith("_cdrf_") or any(keyword.iskeyword(p) for p in name.split(".")):
                        rep.add(w, f"reserved expression name {name!r}")
                    if name in visible:
                        rep.add(w, f"feature {name!r} shadows the parameter of that name")
                    if (f.type == "anchor") != (name == "anchor") or (name == "anchor" and kind != "node_types"):
                        rep.add(w, "only a node type's feature `anchor` has type anchor, and it must")
                    if (m := domain_problem(f, f.value if f.fixed else f.default)) is not None:
                        rep.add(w, m)


def _asset_problems(reg: Registry, rep: Report) -> None:
    for ctx in reg.ctxs:
        if ctx.space.modules or ctx.space.measurements:
            from .program import GraphProgram
            from .model import Graph, SpaceRef
            from .starlark_runtime import StarlarkError
            try:
                context = GraphProgram(reg, Graph(SpaceRef(reg.root.space.name, reg.hash))).context(ctx)
                for name in ctx.space.modules or {}:
                    context.execution._load(name)
            except (StarlarkError, ValueError, SyntaxError) as exc:
                rep.add(ctx.where + "/modules", str(exc), getattr(exc, "kind", "syntax"))
        for path, h in (ctx.space.assets or {}).items():
            w = ctx.where + pointer("assets", path)
            base = ctx.asset_base(path)
            if base is None:
                continue  # read from text: nothing to check against
            p = Path(base) / path
            if not p.is_file():
                rep.add(w, f"asset {path!r} not found")
            elif "sha256:" + sha256_file(p) != h:
                rep.add(w, f"asset {path!r} has a different sha256")


def space_problems(reg: Registry, graphs=None) -> list[Problem]:
    """Every problem with a loaded space (SPEC §10.1, last paragraph). Expressions are evaluated at defaults:
    unknown names and type mismatches count, arithmetic failures don't."""
    rep = Report(space_mode=True)
    rep.deferred = {"graph", "measurements"} | {name for ctx in reg.ctxs for name in ctx.space.modules or {}}
    rep.problems.extend(reg.problems)
    _asset_problems(reg, rep)
    _feature_problems(reg, rep)
    for ctx in reg.ctxs:
        default_root = ctx.space.default_root
        if default_root is not None:
            entry = reg.node_types.get(ctx.q(default_root))
            if entry is None:
                rep.add(ctx.where + "/default_root", f"no node type {default_root!r}")
            elif not entry[0].root:
                rep.add(ctx.where + "/default_root", f"node type {default_root!r} does not have root: true")
    params = {q: f.value if f.fixed else f.default for q, (f, _) in reg.parameters.items()}
    R = Resolver(reg, params, rep)
    for q in reg.materials:
        R.material(q)

    for q, (g, ctx) in reg.groups.items():
        if not any(reg.quiet_match(ctx, g.value, k) for k in ("node", "edge", "hyperedge")):
            rep.add(ctx.where + pointer("parameters", ctx.local(q)), f"group {ctx.local(q)!r} matches nothing")

    for q, (ref, ctx) in reg.references.items():
        available = reg.node_types if ref.type == "node_type" else (graphs if ctx is reg.root else ctx.graphs) or {}
        target = ctx.q(ref.value) if ref.type == "node_type" else ref.value
        if target not in available:
            kind = "node type" if ref.type == "node_type" else "graph in the containing document"
            rep.add(ctx.where + pointer("parameters", ctx.local(q), "value"), f"no {kind} {ref.value!r}")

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
        pports = {p: [x for x in fake(p).ports if _port_matches(et.parent_port, x)] for p in parents}
        cports = {c: [x for x in fake(c).ports if _port_matches(et.child_port, x)] for c in children}
        if parents and not any(pports.values()):
            rep.add(w + "/parent_port", f"no parent type has a port matching {et.parent_port!r}")
        if children and not any(cports.values()):
            rep.add(w + "/child_port", f"no child type has a port matching {et.child_port!r}")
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
            from . import expr as X
            try:
                reads = X.names(X.parse(c.expr))
                if not any(n.split(".")[0] in rep.deferred for n in reads) and not any(token in c.expr for token in ("result(", "violation(")):
                    _Ev(scope, rep, cw).bare(c.expr, ("expr",))
            except X.ExprError as exc:
                rep.add(cw + "/expr", str(exc), exc.kind)
        rep.problems.extend(p for p in reg.problems if p not in rep.problems)
    return rep.problems


def validate(doc: CDRF, search: Iterable = (), names: Optional[Iterable[str]] = None,
             full: bool = True) -> list[Problem]:
    """Every problem with `doc`: its space's (if it has one), then its graphs' (if it has any and its space is
    valid). Empty when valid.

    - `search`: directories to look in for spaces by name and hash.
    - `names`: the graphs to check; `None` for all.
    - `full`: `False` checks only the graphs' structure (`graph_structure_problems`), trusting the space: for a
      search that has checked its space once and checks many candidate graphs.
    """
    if not full:
        return source_problems(doc, graph_structure_problems(doc, names, search)) if doc.graphs else []
    probs = []
    if doc.space is not None:
        probs = space_problems(load(doc.space, doc.base, search), doc.graphs)
        if probs:
            return source_problems(doc, probs)
    if doc.graphs:
        _, probs = _resolve_many(doc, names, search, check_space=doc.space is None)
    return source_problems(doc, probs)


_JOINS: dict[int, tuple] = {}  # id(registry) → (registry, {join: its problems})


def graph_constraint_problems(reg: Registry, graph, where: str, label: str = "") -> list[Problem]:
    """Evaluate all constraints on a complete candidate without converting it to a simulator."""
    from .program import GraphProgram, constraint_problems
    params = {q: f.value if f.fixed else (graph.parameters or {}).get(q, f.default)
              for q, (f, _) in reg.parameters.items()}
    return constraint_problems(GraphProgram(reg, graph, params), where, label)


def _join_problems(reg: Registry, et_name: str, pt: str, pp: str, ct: str, cp: str) -> list:
    """`(pointer suffix, message)` for each way edge type `et_name` refuses joining `pt.pp` to `ct.cp`."""
    et, ctx = reg.edge_types[et_name]
    out = []
    for end, t, pat in (("parent", pt, et.parent), ("child", ct, et.child)):
        if t not in reg.quiet_match(ctx, pat, "node"):
            out.append((f"/{end}", f"edge type {et_name} doesn't take {end} type {t}"))
    for end, port, pat in (("parent", pp, et.parent_port), ("child", cp, et.child_port)):
        if not _port_matches(pat, port):
            out.append((f"/{end}_port", f"edge type {et_name} doesn't take {end} port {port!r}"))
    return out


def graph_structure_problems(doc: CDRF, names=None, search: Iterable = ()) -> list[Problem]:
    """The structural rules of SPEC §10.1 for `doc`'s graphs `names` (default all), without resolving them: their
    space ref (1), types (2), edge ends, ports, patterns and `where` (4), one edge per port (5), hyperedge members
    and roles (6, members only), the root (9), and all expression constraints. No value-domain or body checks: a graph
    that passes may still fail `validate`. Assumes the space itself is valid.

    A `where` whose scope holds an expression (a derived feature) is left to `validate`.
    """
    from . import expr as X
    from .hashing import space_hash
    from .resolve import graph_names
    names = graph_names(doc, names)
    reg = load(doc.space, doc.base, search)
    memo = _JOINS.get(id(reg))
    if memo is None or memo[0] is not reg:
        if len(_JOINS) >= 64:
            _JOINS.clear()
        memo = _JOINS[id(reg)] = (reg, {})
    memo = memo[1]
    h, G = space_hash(doc.space), len(names)
    probs = []
    for name in names:
        g, gw, lab = doc.graphs[name], pointer("graphs", name), f"graph {name!r}: " if G > 1 else ""
        def add(w, m, details=None):
            probs.append(Problem(gw + w, lab + m, details))
        if (g.space.name, g.space.hash) != (doc.space.name, h):
            add("/space", f"names {g.space.name!r} {g.space.hash}; the file's space is {doc.space.name!r} {h}")
        nodes = g.nodes or {}
        types = {}
        for nid, n in nodes.items():
            if n.type in reg.node_types:
                types[nid] = reg.node_types[n.type][0]
            else:
                add(pointer("nodes", nid, "type"), f"no node type {n.type!r}")
        params = None
        program = None
        used = {}
        for eid, e in (g.edges or {}).items():
            w = "/edges/" + eid
            ok = e.type in reg.edge_types
            if not ok:
                add(w + "/type", f"no edge type {e.type!r}")
            for end, port in (("parent", e.ports[0]), ("child", e.ports[1])):
                nid = getattr(e, end)
                if nid not in nodes:
                    add(w + f"/{end}", f"no node {nid!r}")
                    ok = False
                elif nid in types and port not in (types[nid].ports or {}):
                    add(w + f"/{end}_port", f"node {nid!r} ({nodes[nid].type}) has no port {port!r}")
                    ok = False
                else:
                    if (nid, port) in used:
                        add(w, f"port {nid}.{port} already carries edge {used[(nid, port)]!r}")
                    used[(nid, port)] = eid
            if not ok or e.parent not in types or e.child not in types:
                continue
            pt, ct = nodes[e.parent].type, nodes[e.child].type
            key = (e.type, pt, e.ports[0], ct, e.ports[1])
            if key not in memo:
                memo[key] = _join_problems(reg, *key)
            for suffix, m in memo[key]:
                add(w + suffix, m)
            et = reg.edge_types[e.type][0]
            fine = not memo[key]
            if not fine or et.where is None:
                continue
            if params is None:
                params = {q: f.value if f.fixed else (g.parameters or {}).get(q, f.default)
                          for q, (f, _) in reg.parameters.items()}
            if program is None:
                from .program import GraphProgram
                program = GraphProgram(reg, g, params)
            shared = g.shared or {}
            ctx = reg.edge_types[e.type][1]
            scope = {**params_scope(ctx, params), **feature_values(et.features, e.features, shared.get(e.type), None, "")}
            for end, nid in (("parent", e.parent), ("child", e.child)):
                for k, v in feature_values(types[nid].features, nodes[nid].features, shared.get(nodes[nid].type),
                                           None, "").items():
                    scope[f"{end}.{k}"] = v
            if any(isinstance(v, str) and "${" in v for v in scope.values()):
                continue
            try:
                scope["__cdrf_context__"] = program.context(ctx)
                result = X.evaluate(X.parse(et.where), scope, et.where)
                if type(result) is not bool:
                    add(w, "edge where must return a bool", {"kind": "type"})
                elif not result:
                    add(w, f"edge type {e.type}'s `where` ({et.where}) is false here")
            except X.ExprError as exc:
                add(w, str(exc), {"kind": exc.kind})
        for hid, he in (g.hyperedges or {}).items():
            w = pointer("hyperedges", hid)
            if he.type not in reg.hyperedge_types:
                add(w + "/type", f"no hyperedge type {he.type!r}")
                continue
            ht, ctx = reg.hyperedge_types[he.type]
            if set(he.members) != set(ht.members):
                add(w + "/members", f"roles {sorted(he.members)}; type {he.type} has {sorted(ht.members)}")
            for role, mid in he.members.items():
                m = ht.members.get(role)
                if m is None:
                    continue
                kind, pool = ("node", nodes) if m.node is not None else ("edge", g.edges or {})
                if mid not in pool:
                    add(w + f"/members/{role}", f"no {kind} {mid!r}")
                    continue
                t = pool[mid].type
                if t not in reg.quiet_match(ctx, m.node if kind == "node" else m.edge, kind):
                    add(w + f"/members/{role}", f"role {role} doesn't take {kind} type {t}")
        _, error = graph_root(g, reg)
        if error:
            add("/root", error)
        probs.extend(graph_constraint_problems(reg, g, gw, lab))
    return probs


def check(doc: CDRF, search: Iterable = ()) -> None:
    """Raise `ValidationError` unless `doc` is valid."""
    probs = validate(doc, search)
    if probs:
        raise ValidationError(probs)
