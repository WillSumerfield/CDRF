"""Graph-backed Starlark scopes, module assets, measurements and constraint results."""
from __future__ import annotations

import ast
import dataclasses
import hashlib
import keyword
from pathlib import Path

from . import expr as X
from .starlark_runtime import Execution, ModuleSource, StarlarkError

_GRAPH_API = Path(__file__).with_name("graph_queries.star").read_text(encoding="utf-8")
_STDLIB = Path(__file__).with_name("stdlib.star").read_bytes()


def _ref(kind, identifier):
    return {"kind": kind, "id": identifier}


def _module_exports(source):
    """Public top-level declarations; Starlark itself validates and executes the source."""
    tree = ast.parse(source)
    names = set()
    for item in tree.body:
        if isinstance(item, ast.FunctionDef):
            names.add(item.name)
        elif isinstance(item, ast.Assign):
            for target in item.targets:
                names.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name))
    return sorted(n for n in names if not n.startswith("_"))


def module_sources(ctx):
    out = {"cdrf": ModuleSource(_STDLIB, "sha256:" + hashlib.sha256(_STDLIB).hexdigest(), "cdrf/stdlib.star")}
    for name, declaration in (ctx.space.modules or {}).items():
        if name == "cdrf":
            raise StarlarkError("module name 'cdrf' is reserved", "name")
        if Path(declaration.path).suffix != ".star":
            raise StarlarkError(f"module {name!r} must use a .star file", "asset")
        base = ctx.asset_base(declaration.path)
        if base is None:
            raise StarlarkError(f"module {name!r} requires an asset base directory", "asset")
        path = Path(base) / declaration.path
        try:
            if path.stat().st_size > 1_000_000:
                raise StarlarkError(f"module {name!r} exceeds source size limit", "resource")
            data = path.read_bytes()
        except OSError as exc:
            raise StarlarkError(f"module {name!r}: {exc}", "asset") from exc
        entry = ModuleSource(data, declaration.hash, str(path))
        entry.text(1_000_000)
        out[name] = entry
    return out


class GraphProgram:
    """One immutable graph's lazy data and cached dependencies, shared across Space scopes."""

    def __init__(self, registry, graph, parameters=None):
        self.registry, self.graph = registry, graph
        self.parameters = parameters or {}
        self.tables = {kind: getattr(graph, kind + "s", None) or {} for kind in ("node", "edge", "hyperedge")}
        self._contexts, self._cache, self._active = {}, {}, []
        self._adjacency = None
        self._tree = None
        self._aux = None

    def context(self, ctx):
        if ctx.prefix not in self._contexts:
            self._contexts[ctx.prefix] = ProgramScope(self, ctx)
        return self._contexts[ctx.prefix]

    def depend(self, key, compute):
        if key in self._active:
            chain = " -> ".join(map(str, [*self._active, key]))
            raise StarlarkError("dependency cycle: " + chain, "dependency")
        if key not in self._cache:
            self._active.append(key)
            try:
                self._cache[key] = compute()
            finally:
                self._active.pop()
        return self._cache[key]

    def declaration(self, ref):
        kind, identifier = ref["kind"], ref["id"]
        if kind in ("joint", "drive"):
            entry = self.aux()[kind][identifier]
            return entry[0], entry[1]
        item = self.tables[kind][identifier]
        return getattr(self.registry, kind + "_types")[item.type]

    def features(self, ref):
        from .resolve import feature_values
        # Joint and drive features are accessed through their owning component.
        if ref["kind"] in ("joint", "drive"):
            return self.features(self.aux()[ref["kind"]][ref["id"]][2])
        item = self.tables[ref["kind"]][ref["id"]]
        decl, _ = self.declaration(ref)
        return feature_values(decl.features, item.features, (self.graph.shared or {}).get(item.type), None, "")

    def feature(self, ref, name, options):
        if set(options) - {"default"}:
            raise StarlarkError("feature accepts only the default keyword", "type")
        features = self.features(ref)
        if name not in features or features[name] is None:
            if "default" in options:
                return options["default"]
            raise StarlarkError(f"{ref['kind']} {ref['id']!r} has no value for feature {name!r}", "name")
        _, ctx = self.declaration(ref)
        value = features[name]
        return self.depend((ref["kind"], ref["id"], "feature", name),
                           lambda: X.value(value, {**self.expression_scope(ref, value), "__cdrf_context__": self.context(ctx)}))

    def expression_scope(self, ref, value):
        scope = self.local_scope(ref)
        owner = self.aux()[ref["kind"]][ref["id"]][2] if ref["kind"] in ("joint", "drive") else ref
        for name in X.field_names(value):
            if name in self.features(ref):
                scope[name] = self.feature(ref, name, {})
            elif owner["kind"] == "edge" and name.startswith(("parent.", "child.")):
                role, feature = name.split(".", 1)
                scope[name] = self.feature(_ref("node", getattr(self.tables["edge"][owner["id"]], role)), feature, {})
        return scope

    def local_scope(self, ref):
        if ref["kind"] in ("joint", "drive"):
            return self.local_scope(self.aux()[ref["kind"]][ref["id"]][2])
        _, ctx = self.declaration(ref)
        scope = {l: v for q, v in self.parameters.items() if (l := ctx.local(q)) is not None}
        scope.update(self.features(ref))
        if ref["kind"] == "edge":
            item = self.tables["edge"][ref["id"]]
            for role in ("parent", "child"):
                scope.update({role + "." + k: v for k, v in self.features(_ref("node", getattr(item, role))).items()})
        elif ref["kind"] == "hyperedge":
            item = self.tables["hyperedge"][ref["id"]]
            decl, _ = self.declaration(ref)
            for role, identifier in item.members.items():
                member = decl.members[role]
                kind = "node" if member.node is not None else "edge"
                scope.update({role + "." + k: v for k, v in self.features(_ref(kind, identifier)).items()})
        return scope

    def field(self, ref, path, options):
        if set(options) - {"default"}:
            raise StarlarkError("field accepts only the default keyword", "type")
        declaration, ctx = self.declaration(ref)
        value = declaration
        for part in path.split("."):
            if dataclasses.is_dataclass(value):
                value = getattr(value, part) if part in {f.name for f in dataclasses.fields(value)} else None
            elif isinstance(value, dict):
                value = value.get(part)
            elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
                value = value[int(part)]
            else:
                value = None
            if value is None:
                if "default" in options:
                    return options["default"]
                raise StarlarkError(f"{ref['kind']} {ref['id']!r} has no declared field {path!r}", "name")
        if dataclasses.is_dataclass(value) or isinstance(value, (dict, list)):
            raise StarlarkError("field reads require a scalar declaration path", "type")
        return self.depend((ref["kind"], ref["id"], "field", path),
                           lambda: X.value(value, {**self.expression_scope(ref, value), "__cdrf_context__": self.context(ctx)}))

    def aux(self):
        if self._aux is not None:
            return self._aux
        out = self._aux = {"joint": {}, "drive": {}}
        for nid, node in self.tables["node"].items():
            nt, ctx = self.registry.node_types[node.type]
            for name, drive in (nt.drives or {}).items():
                out["drive"][nid + "." + name] = (drive, ctx, _ref("node", nid), None)
            anchor = (nt.features or {}).get("anchor")
            if anchor:
                selected = self.features(_ref("node", nid)).get("anchor")
                option = (anchor.values or {}).get(selected)
                for i, joint in enumerate(option.joints if option else []):
                    out["joint"][nid + ".anchor/" + str(i)] = (joint, ctx, _ref("node", nid), {"self": nid})
        for eid, edge in self.tables["edge"].items():
            et, ctx = self.registry.edge_types[edge.type]
            for i, joint in enumerate(et.joints or []):
                out["joint"][eid + "/" + str(i)] = (joint, ctx, _ref("edge", eid), {"parent": edge.parent, "child": edge.child})
        return out

    def describe(self, ref):
        kind, identifier = ref["kind"], ref["id"]
        decl, ctx = self.declaration(ref)
        info = {"id": identifier, "type": "", "tags": []}
        if kind in self.tables:
            item = self.tables[kind][identifier]
            info.update(type=item.type, tags=sorted(ctx.q(tag) for tag in decl.tags or []))
            if kind == "edge":
                info.update(parent=_ref("node", item.parent), child=_ref("node", item.child))
                info.update(parent_port=item.parent_port, child_port=item.child_port)
        else:
            _, _, owner, roles = self.aux()[kind][identifier]
            info.update(owner=owner, type=decl.type if kind == "joint" else decl.control)
            if kind == "joint" and decl.driver != "none":
                role, _, drive = decl.driver.partition(".")
                target = roles.get(role)
                if target:
                    info["driver"] = _ref("drive", target + "." + (drive or "main"))
        return info

    def select(self, ctx, kind, pattern):
        if kind in ("joint", "drive"):
            allowed = {r["id"] for r in self.select(ctx, "node", pattern)} if pattern is not None else None
            return [_ref(kind, name) for name, (_, _, owner, roles) in self.aux()[kind].items()
                    if allowed is None or (owner["kind"] == "node" and owner["id"] in allowed) or
                    (owner["kind"] == "edge" and any(n in allowed for n in roles.values()))]
        selected = None
        if pattern is not None:
            matcher = dataclasses.replace(self.registry, problems=[])
            selected = matcher.match(ctx, pattern, kind, "")
            if matcher.problems:
                raise StarlarkError("; ".join(p.message for p in matcher.problems), "name")
        return [_ref(kind, name) for name, item in self.tables[kind].items() if selected is None or item.type in selected]

    def adjacency(self):
        if self._adjacency is None:
            adjacent = {nid: [] for nid in self.tables["node"]}
            for eid, edge in self.tables["edge"].items():
                if edge.parent not in adjacent or edge.child not in adjacent:
                    raise StarlarkError("attachment references a missing node", "topology")
                adjacent[edge.parent].append((edge.child, eid))
                adjacent[edge.child].append((edge.parent, eid))
            self._adjacency = adjacent
        return self._adjacency

    def components(self):
        adjacent, seen, components = self.adjacency(), set(), []
        for node in adjacent:
            if node in seen:
                continue
            component, queue = [], [node]
            seen.add(node)
            for current in queue:
                component.append(_ref("node", current))
                for other, _ in adjacent[current]:
                    if other not in seen:
                        seen.add(other)
                        queue.append(other)
            components.append(component)
        return components

    def rooted(self):
        if self._tree is None:
            from .resolve import graph_root
            nodes = self.tables["node"]
            if not nodes or len(self.components()) != 1 or len(self.tables["edge"]) != len(nodes) - 1:
                raise StarlarkError("rooted traversal requires one nonempty connected acyclic attachment graph", "topology")
            root, error = graph_root(self.graph, self.registry)
            if error:
                raise StarlarkError(error, "topology")
            if root is None:
                for nid in nodes:
                    declaration, _ = self.declaration(_ref("node", nid))
                    anchor = (declaration.features or {}).get("anchor")
                    if anchor and (anchor.values or {}).get(self.features(_ref("node", nid)).get("anchor")) is not None:
                        root = nid
                        break
                root = root if root is not None else next(iter(nodes))
            parents, depths, via, order = {root: None}, {root: 0}, {}, [root]
            for node in order:
                for other, edge in self.adjacency()[node]:
                    if other not in parents:
                        parents[other], depths[other], via[other] = node, depths[node] + 1, edge
                        order.append(other)
            self._tree = root, parents, depths, via, order
        return self._tree

    def query(self, ctx, operation, *args):
        if self.graph is None:
            raise StarlarkError("a complete graph is required for graph-dependent geometry", "context")
        self.context(ctx).execution._check()
        if operation == "select":
            return self.select(ctx, *args)
        if operation == "describe":
            return self.describe(*args)
        if operation == "feature":
            return self.feature(*args)
        if operation == "has_feature":
            return args[1] in self.features(args[0]) and self.features(args[0])[args[1]] is not None
        if operation == "field":
            return self.field(*args)
        if operation == "members":
            ref = args[0]
            item = self.tables["hyperedge"][ref["id"]]
            decl, _ = self.declaration(ref)
            return {role: _ref("node" if decl.members[role].node is not None else "edge", identifier)
                    for role, identifier in item.members.items()}
        if operation == "components":
            return self.components()
        if operation in ("is_connected", "is_acyclic", "is_tree", "cycle_count"):
            components = len(self.components())
            cycles = len(self.tables["edge"]) - len(self.tables["node"]) + components
            return {"is_connected": bool(self.tables["node"]) and components == 1,
                    "is_acyclic": cycles == 0, "is_tree": bool(self.tables["node"]) and components == 1 and cycles == 0,
                    "cycle_count": cycles}[operation]
        if operation in ("neighbors", "degree"):
            adjacent = self.adjacency()[args[0]["id"]]
            return len(adjacent) if operation == "degree" else [_ref("node", n) for n in dict.fromkeys(n for n, _ in adjacent)]
        root, parents, depths, via, order = self.rooted()
        if operation == "root":
            return _ref("node", root)
        if operation == "depth":
            return max(depths.values()) if args[0] is None else depths[args[0]["id"]]
        if operation == "leaves":
            nonleaves = set(parents.values())
            ids, pattern = [n for n in order if n not in nonleaves], args[0]
        else:
            node = args[0]["id"]
            if node not in parents:
                raise StarlarkError(f"no node {node!r}", "name")
            if operation == "parent":
                return _ref("node", parents[node]) if parents[node] is not None else None
            if operation == "children":
                return [_ref("node", n) for n in order if parents[n] == node]
            if operation == "ancestors":
                ids = []
                while parents[node] is not None:
                    node = parents[node]
                    ids.append(node)
                return [_ref("node", n) for n in ids]
            if operation in ("path_nodes", "path_edges", "distance"):
                end = args[1]["id"]
                if end not in parents:
                    raise StarlarkError(f"no node {end!r}", "name")
                left, right = [node], [end]
                while depths[left[-1]] > depths[right[-1]]:
                    left.append(parents[left[-1]])
                while depths[right[-1]] > depths[left[-1]]:
                    right.append(parents[right[-1]])
                while left[-1] != right[-1]:
                    left.append(parents[left[-1]])
                    right.append(parents[right[-1]])
                path = left + list(reversed(right[:-1]))
                if operation == "distance":
                    return len(path) - 1
                if operation == "path_nodes":
                    return [_ref("node", n) for n in path]
                return [_ref("edge", via[a] if parents[a] == b else via[b]) for a, b in zip(path, path[1:])]
            if operation not in ("subtree", "descendants"):
                raise StarlarkError(f"unknown graph operation {operation!r}")
            ids, pattern = [node], args[1]
            selected = {node}
            for current in order:
                if parents[current] in selected:
                    selected.add(current)
                    ids.append(current)
            if operation == "descendants":
                ids = ids[1:]
        allowed = {r["id"] for r in self.select(ctx, "node", pattern)} if pattern is not None else set(ids)
        return [_ref("node", n) for n in ids if n in allowed]


class ProgramScope:
    def __init__(self, graph, ctx):
        self.graph, self.ctx = graph, ctx
        sources = module_sources(ctx)
        self.execution = Execution(sources)
        self.prelude = []
        for alias, module in sources.items():
            if alias == "cdrf":
                continue
            exports = _module_exports(module.text(self.execution.limits.source_bytes))
            loads = [f'_cdrf_{alias}_{i}={name!r}' for i, name in enumerate(exports)]
            if loads:
                self.prelude.append(f'load({alias!r}, ' + ', '.join(loads) + ')')
            self.prelude.append(alias + ' = struct(' + ', '.join(f'{name}=_cdrf_{alias}_{i}' for i, name in enumerate(exports)) + ')')
        measurements = []
        for name, target in (ctx.space.measurements or {}).items():
            if not name.isidentifier() or keyword.iskeyword(name) or name.startswith("_cdrf_") or target.count(".") != 1:
                raise StarlarkError(f"invalid measurement declaration {name!r}: {target!r}", "name")
            alias, function = target.split(".")
            if alias not in sources or alias == "cdrf" or function not in _module_exports(sources[alias].text(self.execution.limits.source_bytes)):
                raise StarlarkError(f"unknown measurement function {target!r}", "name")
            measurements.append(f'{name}={target}')
        self.prelude.append('measurements = struct(' + ', '.join(measurements) + ')')
        self.prelude = '\n'.join(self.prelude) + '\n'

    def evaluate(self, source, scope):
        collisions = ({name.split(".")[0] for name in scope} & {"graph", "measurements", *(self.ctx.space.modules or {})})
        if collisions:
            raise StarlarkError("reserved expression names: " + ", ".join(sorted(collisions)), "name")
        prelude, bindings = X.scope_source(scope)
        return self.execution.evaluate(self.prelude + prelude + _GRAPH_API + '\n(' + source + '\n)', bindings,
                                       {"_query": lambda op, *args: self.graph.query(self.ctx, op, *args)})

    def measurement(self, name, *args):
        key = (self.ctx.prefix, "measurement", name, repr(args))
        return self.graph.depend(key, lambda: self.evaluate(
            f'measurements.{name}(graph, *_measurement_arguments)',
            {"_measurement_arguments": list(args)}))


def constraint_problems(program, where="", label=""):
    """All declared constraints against a complete candidate, preserving structured details."""
    from .files import Problem, pointer
    problems = []
    for ctx in program.registry.ctxs:
        try:
            context = program.context(ctx)
        except (StarlarkError, ValueError, SyntaxError) as exc:
            problems.append(Problem(ctx.where + "/modules", label + str(exc), {"kind": getattr(exc, "kind", "syntax")}))
            continue
        scope = {name: value for qualified, value in program.parameters.items() if (name := ctx.local(qualified)) is not None}
        for index, constraint in enumerate(ctx.space.constraints or []):
            if constraint.expr is None:
                continue
            origin = ctx.where + pointer("constraints", index)
            try:
                targets = [None] if constraint.node_type is None else program.select(ctx, "node", constraint.node_type)
            except StarlarkError as exc:
                problems.append(Problem(origin + "/node_type", label + str(exc), {"kind": exc.kind}))
                continue
            for ref in targets:
                values = dict(scope)
                if ref is not None:
                    values.update({name: program.feature(ref, name, {}) for name in program.features(ref)})
                try:
                    result = context.evaluate(constraint.expr, values)
                    if type(result) is bool:
                        failures = [] if result else [{"message": constraint.description or f"constraint {constraint.expr!r} is false",
                                                        "elements": [ref] if ref else [], "values": {}}]
                    else:
                        failures = validate_result(result, program)
                    for failure in failures:
                        problems.append(Problem(origin, label + failure["message"], {
                            "constraint": origin, "graph": where, **failure}))
                except (StarlarkError, X.ExprError, KeyError, ValueError, TypeError) as exc:
                    problems.append(Problem(origin + "/expr", label + str(exc), {
                        "constraint": origin, "graph": where, "kind": getattr(exc, "kind", "evaluation")}))
    return problems


def validate_result(value, program):
    if not isinstance(value, dict) or set(value) != {"cdrf_result", "violations"} or value["cdrf_result"] is not True:
        raise StarlarkError("constraint must return a bool or result(violations=[...])", "type")
    if not isinstance(value["violations"], list):
        raise StarlarkError("result violations must be a list", "type")
    for violation in value["violations"]:
        if (not isinstance(violation, dict) or set(violation) != {"message", "elements", "values"}
                or not isinstance(violation["message"], str) or not isinstance(violation["elements"], list)
                or not isinstance(violation["values"], dict)):
            raise StarlarkError("invalid structured violation", "type")
        for ref in violation["elements"]:
            if not isinstance(ref, dict) or set(ref) != {"kind", "id"}:
                raise StarlarkError("violation elements require kind and id", "type")
            try:
                program.declaration(ref)
            except (KeyError, TypeError) as exc:
                raise StarlarkError(f"unknown violation element {ref!r}", "name") from exc
    return value["violations"]


def measurements(doc, name=None, args=(), names=None, search=()):
    """Named measurements per graph, using the same scopes as constraints.

    Returns {graph_name: {measurement_name: value}}. A qualified imported measurement
    can be requested explicitly; omitted name queries the root Space's declarations.
    """
    from .files import ValidationError, Problem
    from .resolve import _graph_space, graph_names
    from .space import load
    results = {}
    for graph_name in graph_names(doc, names):
        graph = doc.graphs[graph_name]
        source, problems = _graph_space(doc, graph, "/graphs/" + graph_name, search)
        if problems:
            raise ValidationError(problems)
        registry = load(source.space, source.base, search)
        parameters = {q: f.value if f.fixed else (graph.parameters or {}).get(q, f.default)
                      for q, (f, _) in registry.parameters.items()}
        program = GraphProgram(registry, graph, parameters)
        requested = [name] if name is not None else list(registry.root.space.measurements or {})
        values = {}
        for requested_name in requested:
            matches = [(ctx, n) for ctx in registry.ctxs for n in ctx.space.measurements or {}
                       if ctx.q(n) == requested_name]
            if len(matches) != 1:
                raise KeyError(f"unknown measurement {requested_name!r}")
            ctx, local = matches[0]
            try:
                values[requested_name] = program.context(ctx).measurement(local, *args)
            except (StarlarkError, X.ExprError) as exc:
                raise ValidationError([Problem(ctx.where + "/measurements/" + local, str(exc))]) from exc
        results[graph_name] = values
    return results
