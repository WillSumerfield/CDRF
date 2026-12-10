"""Copy-on-write edits to a document, and a builder for graphs of its space.

Every Space edit returns a new `CDRF` holding a new frozen `Space`: its hash is recomputed, and every held graph's
`space` reference is re-pointed to it. The space hash and the loaded `Registry` are remembered per space object, so
editing in place would leave them stale; a new object never is.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Optional

from .files import ValidationError
from .hashing import space_hash
from .model import CDRF, Edge, Feature, Graph, Hyperedge, Node, Space, SpaceRef

_TABLES = {"node": "node_types", "edge": "edge_types", "hyperedge": "hyperedge_types"}


def ref(doc: CDRF) -> SpaceRef:
    """A graph's reference to `doc`'s space: its name and hash."""
    return SpaceRef(doc.space.name, space_hash(doc.space))


def with_space(doc: CDRF, space: Space) -> CDRF:
    """`doc` holding `space`, every graph's reference re-pointed to it (an existing `path` is kept).

    - `space`: the new space.
    """
    if space is doc.space:
        return doc
    out = dataclasses.replace(doc, space=space)
    if not doc.graphs:
        return out
    r = ref(out)
    graphs = {n: dataclasses.replace(g, space=dataclasses.replace(r, path=g.space.path)) for n, g in doc.graphs.items()}
    return dataclasses.replace(out, graphs=graphs)


def _table(space: Space, kind: str) -> dict:
    return dict(getattr(space, _TABLES[kind]) or {})


def with_type(doc: CDRF, kind: str, name: str, t: Any) -> CDRF:
    """`doc` with `kind` type `name` set to `t`, or removed when `t` is `None`. A new type goes last.

    - `kind`: `node`, `edge` or `hyperedge`.
    - `name`: the type's name in the space (not an import's).
    - `t`: a `NodeType`, `EdgeType` or `HyperedgeType`.
    """
    table = _table(doc.space, kind)
    if t is None:
        if name not in table:
            raise KeyError(f"no {kind} type {name!r}")
        del table[name]
    else:
        table[name] = t
    return with_space(doc, dataclasses.replace(doc.space, **{_TABLES[kind]: table or None}))


def _feature(old: Optional[Feature], f: Optional[Feature], fields: dict, what: str) -> Feature:
    if f is not None:
        if fields:
            raise TypeError("pass a Feature or fields, not both")
        return f
    if old is None:
        if "type" not in fields:
            raise KeyError(f"no {what}; a new one needs a `type`")
        return Feature(**fields)
    return dataclasses.replace(old, **fields)


def with_feature(doc: CDRF, type: str, feature: str, f: Optional[Feature] = None, kind: str = "node",
                 **fields) -> CDRF:
    """`doc` with feature `feature` of type `type` replaced by `f`, or with `fields` changed (a new feature needs a
    `type`).

    - `type`, `kind`: the type, and `node`, `edge` or `hyperedge`.
    - `feature`: the feature's name.
    - `f`: the whole new feature; `fields`: `Feature` fields to change instead (`default`, `min`, `max`,
      `value`…). `value=None` frees a fixed feature.
    """
    table = _table(doc.space, kind)
    if type not in table:
        raise KeyError(f"no {kind} type {type!r}")
    t = table[type]
    feats = dict(t.features or {})
    feats[feature] = _feature(feats.get(feature), f, fields, f"feature {type}.{feature}")
    return with_type(doc, kind, type, dataclasses.replace(t, features=feats))


def with_parameter(doc: CDRF, name: str, p: Optional[Feature] = None, remove: bool = False, **fields) -> CDRF:
    """`doc` with space parameter `name` replaced by `p`, or with `fields` changed (a new one needs a `type`).

    - `name`: the parameter.
    - `p`, `fields`: as `with_feature`.
    - `remove`: remove the parameter instead.
    """
    params = dict(doc.space.parameters or {})
    if remove:
        del params[name]
    else:
        params[name] = _feature(params.get(name), p, fields, f"parameter {name!r}")
    return with_space(doc, dataclasses.replace(doc.space, parameters=params or None))


def with_setting(doc: CDRF, key: str, value: Any) -> CDRF:
    """`doc` with space setting `key` set to `value` (`None` clears it).

    - `key`: a `Settings` field, dotted for a nested one: `material`, `merge_rigid_default`,
      `mujoco.integrator`, `mujoco.joint.armature`…
    - `value`: the new value.
    """
    from . import model
    parts = key.split(".")

    def put(obj, cls, path):
        if obj is None:
            obj = cls()
        name, rest = path[0], path[1:]
        if not any(f.name == name for f in dataclasses.fields(obj)):
            raise KeyError(f"no setting {key!r}")
        if not rest:
            return dataclasses.replace(obj, **{name: value})
        sub = model._strip_optional(model._hints(type(obj))[name])
        return dataclasses.replace(obj, **{name: put(getattr(obj, name), sub, rest)})

    return with_space(doc, dataclasses.replace(doc.space, settings=put(doc.space.settings, model.Settings, parts)))


def with_graph(doc: CDRF, name: str, g: Optional[Graph]) -> CDRF:
    """`doc` with graph `name` set to `g` (re-pointed to `doc`'s space), or dropped when `g` is `None`.

    - `name`: the graph's name.
    - `g`: the graph.
    """
    graphs = dict(doc.graphs or {})
    if g is None:
        if name not in graphs:
            raise KeyError(f"no graph {name!r}")
        del graphs[name]
    else:
        if doc.space is not None and (g.space.name, g.space.hash) != (doc.space.name, space_hash(doc.space)):
            g = dataclasses.replace(g, space=dataclasses.replace(ref(doc), path=g.space.path))
        graphs[name] = g
    return dataclasses.replace(doc, graphs=graphs or None)


_EDGE_TYPES: dict[int, tuple[Any, dict]] = {}  # id(registry) → (registry, {(parent, parent port, child, child port): type})


def edge_type(reg, parent: str, parent_port: str, child: str, child_port: str) -> Optional[str]:
    """The first declared edge type joining node type `parent` at `parent_port` to `child` at `child_port`, or
    `None`. Its `where` is not checked (it reads feature values).

    - `reg`: the space's `Registry`.
    """
    from .resolve import _port_matches
    hit = _EDGE_TYPES.get(id(reg))
    if hit is None or hit[0] is not reg:
        if len(_EDGE_TYPES) >= 64:
            _EDGE_TYPES.clear()
        hit = _EDGE_TYPES[id(reg)] = (reg, {})
    memo, key = hit[1], (parent, parent_port, child, child_port)
    if key not in memo:
        memo[key] = next((q for q, (et, ctx) in reg.edge_types.items()
                          if _port_matches(et.parent_port, parent_port, "out")
                          and _port_matches(et.child_port, child_port, "in")
                          and parent in reg.quiet_match(ctx, et.parent, "node")
                          and child in reg.quiet_match(ctx, et.child, "node")), None)
    return memo[key]


class GraphBuilder:
    """Builds one graph of a document's space, node by node.

    - `doc`: a document holding the space.
    - `search`: directories its imports are found in.
    """

    def __init__(self, doc: CDRF, search=()):
        from .space import load
        self.doc, self.reg = doc, load(doc.space, doc.base, search)
        self.nodes: dict[str, Node] = {}
        self.edges: dict[str, Edge] = {}
        self.hyperedges: dict[str, Hyperedge] = {}
        self.parameters: dict[str, Any] = {}
        self.shared: dict[str, dict] = {}
        self.torso: Optional[str] = None

    def node(self, id: str, type: str, features: Optional[dict] = None, merge_rigid: Optional[bool] = None,
             torso: bool = False) -> str:
        """Add node `id` of `type`; returns `id`.

        - `features`: its free feature values.
        - `merge_rigid`: as `Node.merge_rigid`.
        - `torso`: make it the graph's torso.
        """
        if id in self.nodes:
            raise ValueError(f"node {id!r} already added")
        self.nodes[id] = Node(type, features or None, merge_rigid)
        if torso:
            self.torso = id
        return id

    def edge(self, parent: str, child: str, parent_port: str = "out", child_port: str = "in",
             type: Optional[str] = None, features: Optional[dict] = None, initial: Optional[list] = None,
             id: Optional[str] = None) -> str:
        """Join node `parent` at `parent_port` to node `child` at `child_port`; returns the edge's id.

        - `type`: the edge type; `None` takes the first declared one that joins the two node types at these ports
          (raising if there is none).
        - `features`, `initial`: as `Edge`.
        - `id`: the edge's id; default `child`'s id (a node is the child of at most one tree edge).
        """
        id = child if id is None else id
        if id in self.edges:
            raise ValueError(f"edge {id!r} already added")
        if type is None:
            pt, ct = self.nodes[parent].type, self.nodes[child].type
            type = edge_type(self.reg, pt, parent_port, ct, child_port)
            if type is None:
                raise ValidationError([f"no edge type joins {pt}.{parent_port} to {ct}.{child_port}"])
        self.edges[id] = Edge(type, parent, child, None if parent_port == "out" else parent_port,
                              None if child_port == "in" else child_port, features or None, initial)
        return id

    def hyperedge(self, id: str, type: str, members: dict, features: Optional[dict] = None) -> str:
        """Add hyperedge `id` of `type`; returns `id`.

        - `members`: role → node or edge id.
        - `features`: its free feature values.
        """
        if id in self.hyperedges:
            raise ValueError(f"hyperedge {id!r} already added")
        self.hyperedges[id] = Hyperedge(type, dict(members), features or None)
        return id

    def build(self) -> Graph:
        """The graph, naming the document's space."""
        return Graph(ref(self.doc), self.torso, self.parameters or None,
                     {k: dict(v) for k, v in self.shared.items()} or None, dict(self.nodes) or None,
                     dict(self.edges) or None, dict(self.hyperedges) or None)
