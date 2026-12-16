def _elements(refs):
    return [_element(ref) for ref in refs]

def _optional(ref):
    return None if ref == None else _element(ref)

def _element(ref):
    info = _query("describe", ref)
    return struct(
        ref=ref,
        id=info["id"],
        kind=ref["kind"],
        type=info["type"],
        tags=info["tags"],
        feature=lambda name, **options: _query("feature", ref, name, options),
        has_feature=lambda name: _query("has_feature", ref, name),
        field=lambda path, **options: _query("field", ref, path, options),
        owner=_optional(info.get("owner")),
        parent=_optional(info.get("parent")),
        child=_optional(info.get("child")),
        parent_port=info.get("parent_port"),
        child_port=info.get("child_port"),
        driver=_optional(info.get("driver")),
        members=lambda: {k: _element(v) for k, v in _query("members", ref).items()},
    )

def _ref(node):
    return node.ref if type(node) == "struct" else {"kind": "node", "id": node}

graph = struct(
    nodes=lambda pattern=None: _elements(_query("select", "node", pattern)),
    edges=lambda pattern=None: _elements(_query("select", "edge", pattern)),
    hyperedges=lambda pattern=None: _elements(_query("select", "hyperedge", pattern)),
    joints=lambda pattern=None: _elements(_query("select", "joint", pattern)),
    drives=lambda pattern=None: _elements(_query("select", "drive", pattern)),
    neighbors=lambda node: _elements(_query("neighbors", _ref(node))),
    degree=lambda node: _query("degree", _ref(node)),
    components=lambda: [_elements(c) for c in _query("components")],
    is_connected=lambda: _query("is_connected"),
    is_acyclic=lambda: _query("is_acyclic"),
    is_tree=lambda: _query("is_tree"),
    cycle_count=lambda: _query("cycle_count"),
    root=lambda: _element(_query("root")),
    parent=lambda node: _optional(_query("parent", _ref(node))),
    children=lambda node: _elements(_query("children", _ref(node))),
    ancestors=lambda node: _elements(_query("ancestors", _ref(node))),
    descendants=lambda node, pattern=None: _elements(_query("descendants", _ref(node), pattern)),
    subtree=lambda node, pattern=None: _elements(_query("subtree", _ref(node), pattern)),
    leaves=lambda pattern=None: _elements(_query("leaves", pattern)),
    depth=lambda node=None: _query("depth", None if node == None else _ref(node)),
    path_nodes=lambda a, b: _elements(_query("path_nodes", _ref(a), _ref(b))),
    path_edges=lambda a, b: _elements(_query("path_edges", _ref(a), _ref(b))),
    distance=lambda a, b: _query("distance", _ref(a), _ref(b)),
)
