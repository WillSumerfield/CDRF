"""The CDRF document as frozen dataclasses, one per JSON object of SPEC §2–§10.

Every field is the JSON key of the same name; `None` means the key is absent, so a read document writes back
without injecting defaults. Derived-Space recipes are materialized before decoding. Fields marked **E** in the spec hold a literal or an expression string, typed
`Any` here.
"""
from __future__ import annotations

import dataclasses
import typing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Union

VERSION = "4.0"
Num = Any  # a number or an expression string
Pattern = Union[str, list]  # SPEC §3.4


@dataclass(frozen=True)
class Meta:
    description: Optional[str] = None
    authors: Optional[list] = None
    license: Optional[str] = None
    url: Optional[str] = None


@dataclass(frozen=True)
class Frame:
    """`xyz`, and `rpy` or `quat` (SPEC §2)."""
    xyz: Optional[list] = None
    rpy: Optional[list] = None
    quat: Optional[list] = None


@dataclass(frozen=True)
class Dynamics:
    damping: Num = None
    stiffness: Num = None
    spring_ref: Num = None
    friction: Num = None
    armature: Num = None


@dataclass(frozen=True)
class MujocoJoint:
    """A joint's MuJoCo-only settings (SPEC §7.3): limit softness."""
    solreflimit: Optional[list] = None
    solimplimit: Optional[list] = None


@dataclass(frozen=True)
class Joint:
    """A joint of an edge type (SPEC §7.2) or of an anchor (§6.5)."""
    type: Any
    driver: str
    axis: Optional[list] = None
    axes: Optional[list] = None
    limit: Any = None
    dynamics: Optional[Dynamics] = None
    initial: Any = None
    mujoco: Optional[MujocoJoint] = None
    zero_offset: Num = None


@dataclass(frozen=True)
class Anchor:
    joints: list[Joint]
    frame: Optional[Frame] = None


@dataclass(frozen=True)
class Feature:
    """A feature (SPEC §3.3) or parameter (§5). `values`: numeric choices, enum strings, or anchor name → `Anchor` / `None`."""
    type: str
    value: Any = None
    default: Any = None
    min: Optional[float] = None
    max: Optional[float] = None
    values: Union[list, dict[str, Optional[Anchor]], None] = None
    shared: Optional[bool] = None
    unit: Optional[str] = None
    description: Optional[str] = None

    @property
    def fixed(self) -> bool:
        return self.value is not None


@dataclass(frozen=True)
class Gains:
    kp: Num = None
    kd: Num = None
    ki: Num = None


@dataclass(frozen=True)
class Pneumatic:
    area: Num
    bias: Optional[list] = None


@dataclass(frozen=True)
class Muscle:
    range: Optional[list] = None
    force: Num = None
    scale: Num = None
    lmin: Num = None
    lmax: Num = None
    vmax: Num = None
    fpmax: Num = None
    fvmax: Num = None


@dataclass(frozen=True)
class Adhesion:
    force: Num


@dataclass(frozen=True)
class SiteTransmission:
    site: str
    direction: Optional[list] = None


@dataclass(frozen=True)
class Drive:
    """An actuator (SPEC §6.4). `transmission` is `"joint"` or a `SiteTransmission`."""
    control: str
    gear: Num = None
    effort: Num = None
    velocity: Num = None
    action_range: Optional[list] = None
    time_constant: Num = None
    gains: Optional[Gains] = None
    pneumatic: Optional[Pneumatic] = None
    muscle: Optional[Muscle] = None
    adhesion: Optional[Adhesion] = None
    transmission: Union[str, SiteTransmission, None] = None
    axis: Optional[list] = None
    limit: Any = None
    dynamics: Optional[Dynamics] = None
    zero_offset: Num = None


@dataclass(frozen=True)
class Friction:
    static: Num = None
    dynamic: Num = None
    torsional: Num = None
    rolling: Num = None


@dataclass(frozen=True)
class Contact:
    stiffness: Num = None
    damping: Num = None


@dataclass(frozen=True)
class MujocoContact:
    """A material's or shape's MuJoCo-only contact settings (SPEC §7.1)."""
    condim: Optional[int] = None
    solimp: Optional[list] = None
    solref: Optional[list] = None
    priority: Optional[int] = None


@dataclass(frozen=True)
class VsimContact:
    """A material's or shape's VSim-only contact settings (SPEC §7.1)."""
    roughness: Num = None


@dataclass(frozen=True)
class Elastic:
    youngs_modulus: Num
    poisson_ratio: Num
    damping: Num = None


@dataclass(frozen=True)
class Material:
    density: Num = None
    friction: Optional[Friction] = None
    restitution: Num = None
    contact: Optional[Contact] = None
    margin: Num = None
    mujoco: Optional[MujocoContact] = None
    vsim: Optional[VsimContact] = None
    elastic: Optional[Elastic] = None


@dataclass(frozen=True)
class Box:
    size: list


@dataclass(frozen=True)
class Sphere:
    radius: Num


@dataclass(frozen=True)
class Cylinder:
    radius: Num
    length: Num


@dataclass(frozen=True)
class Capsule:
    radius: Num
    length: Num


@dataclass(frozen=True)
class Ellipsoid:
    radii: list


@dataclass(frozen=True)
class Mesh:
    path: str
    convex: Optional[str] = None


GEOMETRIES = ("box", "sphere", "cylinder", "capsule", "ellipsoid", "mesh")


class _Shape:
    @property
    def geometry(self) -> tuple[str, Any]:
        """`(kind, geometry)` for the one geometry the shape has."""
        return next((g, getattr(self, g)) for g in GEOMETRIES if getattr(self, g) is not None)


@dataclass(frozen=True)
class CollisionShape(_Shape):
    frame: Optional[Frame] = None
    box: Optional[Box] = None
    sphere: Optional[Sphere] = None
    cylinder: Optional[Cylinder] = None
    capsule: Optional[Capsule] = None
    ellipsoid: Optional[Ellipsoid] = None
    mesh: Optional[Mesh] = None
    material: Optional[str] = None
    density: Num = None
    friction: Optional[Friction] = None
    restitution: Num = None
    contact: Optional[Contact] = None
    margin: Num = None
    mujoco: Optional[MujocoContact] = None
    vsim: Optional[VsimContact] = None
    group: Optional[str] = None


@dataclass(frozen=True)
class VisualShape(_Shape):
    frame: Optional[Frame] = None
    box: Optional[Box] = None
    sphere: Optional[Sphere] = None
    cylinder: Optional[Cylinder] = None
    capsule: Optional[Capsule] = None
    ellipsoid: Optional[Ellipsoid] = None
    mesh: Optional[Mesh] = None
    color: Optional[list] = None
    texture: Optional[str] = None


@dataclass(frozen=True)
class Inertia:
    ixx: Num
    iyy: Num
    izz: Num
    ixy: Num = None
    ixz: Num = None
    iyz: Num = None


@dataclass(frozen=True)
class Inertial:
    mass: Num
    com: Optional[list] = None
    inertia: Optional[Inertia] = None


@dataclass(frozen=True)
class Deformable:
    kind: str
    material: str
    mesh: Optional[str] = None
    thickness: Num = None
    length: Num = None
    radius: Num = None
    segments: Optional[int] = None


@dataclass(frozen=True)
class Body:
    """Rigid (`collision`, `visual`, `inertial`, `scale`, `scaling`) or deformable (`deformable`, `visual`)."""
    inertial: Optional[Inertial] = None
    scaling: Optional[str] = None
    scale: Optional[list] = None
    collision: Optional[list[CollisionShape]] = None
    visual: Optional[list[VisualShape]] = None
    deformable: Optional[Deformable] = None


@dataclass(frozen=True)
class Sensor:
    kind: str
    noise: Num = None
    fov: Num = None
    resolution: Optional[list] = None
    max_range: Num = None


@dataclass(frozen=True)
class Wrap:
    sphere: Optional[Sphere] = None
    cylinder: Optional[Cylinder] = None


@dataclass(frozen=True)
class Site:
    """A site (SPEC §6.2): an inline frame plus an optional sensor or wrap surface."""
    xyz: Optional[list] = None
    rpy: Optional[list] = None
    quat: Optional[list] = None
    sensor: Optional[Sensor] = None
    wrap: Optional[Wrap] = None

    @property
    def frame(self) -> Frame:
        return Frame(self.xyz, self.rpy, self.quat)


@dataclass(frozen=True)
class NodeType:
    features: Optional[dict[str, Feature]] = None
    ports: Optional[dict[str, Frame]] = None
    sites: Optional[dict[str, Site]] = None
    body: Optional[Body] = None
    drives: Optional[dict[str, Drive]] = None
    root: Optional[bool] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None


@dataclass(frozen=True)
class Compliance:
    stiffness: list
    damping: Optional[list] = None


@dataclass(frozen=True)
class EdgeType:
    parent: Pattern
    child: Pattern
    parent_port: str
    child_port: str
    where: Optional[str] = None
    mate: Optional[Frame] = None
    joints: Optional[list[Joint]] = None
    compliance: Optional[Compliance] = None
    collide: Optional[bool] = None
    features: Optional[dict[str, Feature]] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None


@dataclass(frozen=True)
class Member:
    node: Optional[Pattern] = None
    edge: Optional[Pattern] = None


@dataclass(frozen=True)
class HyperJoint:
    member: str
    index: Optional[int] = None
    coef: Num = None


@dataclass(frozen=True)
class RouteStep:
    site: Optional[str] = None
    wrap: Optional[str] = None


@dataclass(frozen=True)
class HyperedgeType:
    kind: str
    members: dict[str, Member]
    joints: Optional[list[HyperJoint]] = None
    ratio: Num = None
    offset: Num = None
    route: Optional[list[RouteStep]] = None
    crank: Optional[str] = None
    slider: Optional[str] = None
    rod_length: Num = None
    rest_length: Num = None
    stiffness: Num = None
    damping: Num = None
    limit: Optional[list] = None
    drive: Optional[Drive] = None
    features: Optional[dict[str, Feature]] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None


@dataclass(frozen=True)
class SpaceRef:
    name: str
    hash: str
    path: Optional[str] = None


@dataclass(frozen=True)
class CollisionGroup:
    collides_with: list


@dataclass(frozen=True)
class CollisionRules:
    groups: Optional[dict[str, CollisionGroup]] = None
    exclude: Optional[list] = None


@dataclass(frozen=True)
class MujocoCoupling:
    """How stiffly MuJoCo holds a coupling (SPEC §7.3)."""
    solref: Optional[list] = None
    solimp: Optional[list] = None


@dataclass(frozen=True)
class MujocoSettings:
    """The space's MuJoCo-only settings (SPEC §7.3)."""
    integrator: Optional[str] = None
    joint: Optional[MujocoJoint] = None
    coupling: Optional[MujocoCoupling] = None


@dataclass(frozen=True)
class Settings:
    """Space-wide simulator settings (SPEC §7.3)."""
    material: Optional[str] = None
    mujoco: Optional[MujocoSettings] = None
    merge_rigid_default: Optional[bool] = None


@dataclass(frozen=True)
class Constraint:
    expr: Optional[str] = None
    node_type: Optional[str] = None
    description: Optional[str] = None



@dataclass(frozen=True)
class ScriptModule:
    path: str
    hash: str


@dataclass(frozen=True)
class Space:
    name: str
    config: Optional[dict] = None
    imports: Optional[dict[str, SpaceRef]] = None
    parameters: Optional[dict[str, Feature]] = None
    materials: Optional[dict[str, Material]] = None
    settings: Optional[Settings] = None
    node_types: Optional[dict[str, NodeType]] = None
    edge_types: Optional[dict[str, EdgeType]] = None
    hyperedge_types: Optional[dict[str, HyperedgeType]] = None
    collision: Optional[CollisionRules] = None
    constraints: Optional[list[Constraint]] = None
    assets: Optional[dict[str, str]] = None
    default_root: Optional[str] = None
    asset_sources: Optional[dict] = field(default=None, compare=False, metadata={"json": False})
    modules: Optional[dict[str, ScriptModule]] = None
    measurements: Optional[dict[str, str]] = None


@dataclass(frozen=True)
class Node:
    type: str
    features: Optional[dict] = None
    merge_rigid: Optional[bool] = None


@dataclass(frozen=True)
class Edge:
    type: str
    parent: str
    child: str
    parent_port: str
    child_port: str
    features: Optional[dict] = None
    initial: Optional[list] = None

    @property
    def ports(self) -> tuple[str, str]:
        """The explicitly selected `(parent port, child port)`."""
        return self.parent_port, self.child_port


@dataclass(frozen=True)
class Hyperedge:
    type: str
    members: dict[str, str]
    features: Optional[dict] = None


@dataclass(frozen=True)
class Graph:
    space: SpaceRef
    root: Optional[str] = None
    parameters: Optional[dict] = None
    shared: Optional[dict[str, dict]] = None
    nodes: Optional[dict[str, Node]] = None
    edges: Optional[dict[str, Edge]] = None
    hyperedges: Optional[dict[str, Hyperedge]] = None


@dataclass(frozen=True)
class CDRF:
    """One `.cdrf` file. `base` is the directory it was read from (assets and imports resolve against it); it is
    not written."""
    cdrf: str = VERSION
    meta: Optional[Meta] = None
    space: Optional[Space] = None
    graphs: Optional[dict[str, Graph]] = None
    base: Optional[Path] = field(default=None, compare=False, metadata={"json": False})

    # Copy-on-write edits (see `cdrf.edit`): each returns a new document; a Space edit re-points every graph.

    @property
    def hash(self) -> str:
        """The space's hash (SPEC §12)."""
        from .hashing import space_hash
        return space_hash(self.space)

    def with_node_type(self, name: str, t: Optional[NodeType]) -> "CDRF":
        """Node type `name` set to `t`, or removed when `None`."""
        from .edit import with_type
        return with_type(self, "node", name, t)

    def with_edge_type(self, name: str, t: Optional[EdgeType]) -> "CDRF":
        """Edge type `name` set to `t`, or removed when `None`."""
        from .edit import with_type
        return with_type(self, "edge", name, t)

    def with_hyperedge_type(self, name: str, t: Optional[HyperedgeType]) -> "CDRF":
        """Hyperedge type `name` set to `t`, or removed when `None`."""
        from .edit import with_type
        return with_type(self, "hyperedge", name, t)

    def with_feature(self, type: str, feature: str, f: Optional[Feature] = None, kind: str = "node",
                     **fields) -> "CDRF":
        """A type's feature replaced, or its fields changed: `cdrf.edit.with_feature`."""
        from .edit import with_feature
        return with_feature(self, type, feature, f, kind, **fields)

    def with_parameter(self, name: str, p: Optional[Feature] = None, remove: bool = False, **fields) -> "CDRF":
        """A space parameter replaced, changed or removed: `cdrf.edit.with_parameter`."""
        from .edit import with_parameter
        return with_parameter(self, name, p, remove, **fields)

    def with_setting(self, key: str, value: Any) -> "CDRF":
        """A space setting set, dotted for a nested one: `cdrf.edit.with_setting`."""
        from .edit import with_setting
        return with_setting(self, key, value)

    def with_graph(self, name: str, g: Optional[Graph]) -> "CDRF":
        """Graph `name` set to `g` (pointed at this space), or dropped when `None`."""
        from .edit import with_graph
        return with_graph(self, name, g)


# --- codec ----------------------------------------------------------------------------------------------------

_HINTS: dict[type, dict] = {}

_NAMED_FIELDS = {
    "CDRF": {"graphs"},
    "Space": {"imports", "parameters", "materials", "node_types", "edge_types", "hyperedge_types"},
    "NodeType": {"features", "ports", "sites", "drives"},
    "EdgeType": {"features"},
    "HyperedgeType": {"features", "members"},
    "Feature": {"values"},
    "CollisionRules": {"groups"},
    "Graph": {"parameters", "shared", "nodes", "edges", "hyperedges"},
    "Node": {"features"},
    "Edge": {"features"},
    "Hyperedge": {"features", "members"},
}


class NamedMap(dict):
    """Qualified entries with their original paths within the serialized collection."""

    def __init__(self, values=(), paths=None):
        super().__init__(values)
        self.paths = paths or {}


def flatten_namespaces(values: dict, prefix: str = "", path: tuple = ()) -> dict:
    """Named entries as full dot paths; a single-map array is a namespace."""
    out = NamedMap()
    for name, value in values.items():
        qual = prefix + name
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict):
            if not value[0]:
                raise ValueError(f"namespace {qual!r} must contain a declaration")
            entries = flatten_namespaces(value[0], qual + ".", path + (name, 0))
        else:
            entries = NamedMap({qual: value}, {qual: path + (name,)})
        overlap = out.keys() & entries.keys()
        if overlap:
            raise ValueError(f"duplicate namespaced declarations: {sorted(overlap)}")
        out.update(entries)
        out.paths.update(entries.paths)
    return out


def nest_namespaces(values: dict) -> dict:
    """Full dot paths as nested single-map arrays, preserving declaration order."""
    out = {}
    for name, value in values.items():
        parts = name.split(".")
        dest = out
        for part in parts[:-1]:
            if part not in dest:
                dest[part] = [{}]
            container = dest[part]
            if not (isinstance(container, list) and len(container) == 1 and isinstance(container[0], dict)):
                raise ValueError(f"namespace {part!r} collides with a declaration")
            dest = container[0]
        if parts[-1] in dest:
            raise ValueError(f"duplicate declaration or namespace {name!r}")
        dest[parts[-1]] = value
    if list(flatten_namespaces(out)) != list(values):
        return dict(values)
    return out


def _hints(cls: type) -> dict:
    if cls not in _HINTS:
        _HINTS[cls] = typing.get_type_hints(cls)
    return _HINTS[cls]


def _strip_optional(tp):
    if typing.get_origin(tp) is Union:
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        return args[0] if len(args) == 1 else Union[tuple(args)]
    return tp


def decode(tp, v):
    """Build `tp` (a dataclass, `list[X]`, `dict[str, X]`, a union or `Any`) from parsed JSON `v`."""
    if v is None:
        return None
    tp = _strip_optional(tp)
    origin = typing.get_origin(tp)
    if origin is Union:  # pick by JSON type
        for a in typing.get_args(tp):
            o = typing.get_origin(a) or a
            if (dataclasses.is_dataclass(o) and isinstance(v, dict)) or (o in (list, dict, str) and isinstance(v, o)):
                return decode(a, v)
        return v
    if origin is list:
        (x,) = typing.get_args(tp) or (Any,)
        return [decode(x, i) for i in v]
    if origin is dict:
        x = (typing.get_args(tp) or (str, Any))[1]
        out = {k: decode(x, i) for k, i in v.items()}
        return NamedMap(out, v.paths) if isinstance(v, NamedMap) else out
    if dataclasses.is_dataclass(tp):
        hints = _hints(tp)
        named = _NAMED_FIELDS.get(tp.__name__, ())
        fields = {}
        for k, value in v.items():
            if k in named and isinstance(value, dict):
                value = flatten_namespaces(value)
                nest_namespaces(value)
                if tp is Graph and k == "shared":
                    value = {q: flatten_namespaces(features) for q, features in value.items()}
            fields[k] = decode(hints[k], value)
        return tp(**fields)
    return v


def encode(v, namespaces: bool = True):
    """The JSON value of a dataclass tree; `None` fields are left out."""
    if dataclasses.is_dataclass(v):
        out = {}
        named = _NAMED_FIELDS.get(type(v).__name__, ())
        for f in dataclasses.fields(v):
            value = getattr(v, f.name)
            if not f.metadata.get("json", True) or value is None:
                continue
            value = encode(value, namespaces)
            if namespaces and type(v) is Graph and f.name == "shared":
                value = {q: nest_namespaces(features) for q, features in value.items()}
            out[f.name] = nest_namespaces(value) if namespaces and f.name in named and isinstance(value, dict) else value
        return out
    if isinstance(v, list):
        return [encode(i, namespaces) for i in v]
    if isinstance(v, dict):
        return {k: encode(i, namespaces) for k, i in v.items()}
    return v
