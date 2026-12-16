"""Resolve a graph to numbers (SPEC §6–§10), checking the rules of §10.1 on the way.

The result is graph-shaped and simulator-neutral: every expression evaluated, every default filled, drives merged
into the joints they turn, mass properties computed. `layout` lays it out as trees for converters that need one.

`resolve_many` resolves a batch of graphs of one space together, element type by element type, each formula once
per group as numpy arrays; `resolve` is a batch of one.
"""
from __future__ import annotations

import copy
import dataclasses
import hashlib
import math
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable, Optional, Union

import numpy as np

from . import expr as X
from . import inertia as M
from .files import Problem, ValidationError, pointer, source_problems
from .frames import I3, Mat, Tf, Vec, matmul, mat_vec, quat_matrix, rpy_matrix, transpose
from .model import (Body, CollisionShape, CDRF, Drive, Edge, EdgeType, Feature, Frame, Graph, HyperedgeType,
                    Joint, Material, NodeType, Site, VisualShape)
from .space import Ctx, Registry, find_space, load

JOINT_TYPES = ("revolute", "continuous", "prismatic", "spherical", "universal")
_DYN = ("damping", "stiffness", "spring_ref", "friction", "armature")
_BAD = object()


def _present(o) -> dict:
    return {} if o is None else vars(o)


# --- resolved data -------------------------------------------------------------------------------------------

@dataclass
class RShape:
    """One shape in its node's frame.

    - `kind`: `box`, `sphere`, `cylinder`, `capsule`, `ellipsoid` or `mesh`.
    - `dims`: `size`, `radius`, `length`, `radii` as SPEC §6.3; a mesh has `path` (rendered, relative to `base`),
      `convex` and `scale` (per axis of the mesh's own frame, the body scale carried into it).
    - `frame`: the shape frame (a mesh's position already scaled by the body scale).
    - Collision shapes: `material` (qualified name), `density`, `friction` (`static dynamic torsional rolling`),
      `restitution`, `contact` (`stiffness damping`), `margin`, `mujoco` and `vsim` (their set fields; SPEC §7.1),
      `group` (qualified, or `default`). Missing fields are `None` (`mujoco`, `vsim`: empty): the converter's
      default.
    - Visual shapes: `color`, `texture`.
    """
    kind: str
    dims: dict
    frame: Tf
    material: Optional[str] = None
    density: Optional[float] = None
    friction: Optional[dict] = None
    restitution: Optional[float] = None
    contact: Optional[dict] = None
    margin: Optional[float] = None
    mujoco: dict = field(default_factory=dict)
    vsim: dict = field(default_factory=dict)
    group: str = "default"
    color: Optional[tuple] = None
    texture: Optional[str] = None
    base: Optional[Path] = None


@dataclass
class RDeformable:
    """A deformable body: `kind` (`volume shell cable`), `mesh`, `material`, its `elastic` numbers, `density` and
    the kind's sizes. Format-only in 1.0: converters report it."""
    kind: str
    material: str
    elastic: dict
    density: Optional[float]
    mesh: Optional[str] = None
    thickness: Optional[float] = None
    length: Optional[float] = None
    radius: Optional[float] = None
    segments: Optional[int] = None


@dataclass
class RBody:
    """A node's body.

    - `collision`, `visual`: shapes; `visual` is the collision shapes when the file gives none.
    - `mass`: mass properties in the node frame (explicit and scaled, or density × volume), `None` if massless.
    - `explicit`: whether `mass` came from an `inertial`.
    - `scale`: the body scale.
    - `deformable`: set for a deformable body.
    """
    collision: list[RShape]
    visual: list[RShape]
    mass: Optional[M.MassProps]
    explicit: bool
    scale: Vec = (1.0, 1.0, 1.0)
    deformable: Optional[RDeformable] = None


@dataclass
class RDrive:
    """A drive (SPEC §6.4), numbers only. `None` means unlimited / absent. `axis` is in the drive's node frame."""
    name: str
    control: str
    gear: float = 1.0
    effort: Optional[float] = None
    velocity: Optional[float] = None
    action_range: Optional[tuple] = None
    time_constant: float = 0.0
    gains: Optional[dict] = None
    pneumatic: Optional[dict] = None
    muscle: Optional[dict] = None
    adhesion: Optional[dict] = None
    transmission: Union[str, dict] = "joint"
    axis: Optional[Vec] = None
    limit: Any = None
    dynamics: dict = field(default_factory=dict)
    zero_offset: Optional[float] = None


@dataclass
class RJoint:
    """A joint, drive fields merged in.

    - `name`: `e/k` for joint `k` of edge `e`, `n.anchor/k` for an anchor joint (SPEC §11.1).
    - `driver`: `(node id, drive name)` of the drive that turns it, or `None` (passive).
    - `axis` (revolute, continuous, prismatic) / `axes` (universal): unit vectors in the parent port frame (anchor
      joints: the world frame), with preceding joints' zero offsets applied.
    - `limit`: `(lo, hi)`; a cone half-angle for spherical; `None` for continuous.
    - `dynamics`: all five fields, missing ones 0.
    - `initial`: the start position, or `None`.
    - `mujoco`: its MuJoCo-only settings (SPEC §7.3), the space's `settings.mujoco.joint` under its own.
    - `zero_offset`: hinge reference rotation in radians, already included in the edge's zero pose or anchor frame.
    """
    name: str
    type: str
    driver: Optional[tuple[str, str]]
    axis: Optional[Vec] = None
    axes: Optional[list[Vec]] = None
    limit: Any = None
    dynamics: dict = field(default_factory=dict)
    initial: Any = None
    mujoco: dict = field(default_factory=dict)
    zero_offset: float = 0.0


@dataclass
class RAnchor:
    """A node's anchor option: `frame` (the node frame in the world at zero), joints world → node in order."""
    option: str
    frame: Tf
    joints: list[RJoint]


@dataclass
class RSite:
    """A site: `frame` in the node frame; `sensor` its resolved fields (`kind`, `noise`, …); `wrap`
    `(kind, dims)`."""
    frame: Tf
    sensor: Optional[dict] = None
    wrap: Optional[tuple[str, dict]] = None


@dataclass
class RNode:
    """One node. `features`: every feature's value; `user`: the user features among them (SPEC §3.3).
    `merge_rigid`: the graph node's permission, else the root space default, else True (SPEC §11.2).
    `tags`: immutable inherited type tags qualified from the root Space (SPEC §3.5)."""
    id: str
    type: str
    features: dict
    user: dict
    ports: dict[str, Tf]
    sites: dict[str, RSite]
    drives: dict[str, RDrive]
    body: Optional[RBody]
    anchor: Optional[RAnchor]
    merge_rigid: bool = True
    tags: frozenset[str] = field(default_factory=frozenset)


@dataclass
class REdge:
    """One edge. `zero`: the child's node frame in the parent's with every reported joint coordinate at 0,
    including hinge zero offsets. `mate` retains the declared mate transform.
    `compliance`: `{"stiffness": 6, "damping": 6}` or `None`.
    `tags`: immutable inherited type tags qualified from the root Space (SPEC §3.5)."""
    id: str
    type: str
    parent: str
    parent_port: str
    child: str
    child_port: str
    mate: Tf
    joints: list[RJoint]
    zero: Tf
    compliance: Optional[dict]
    collide: bool
    features: dict
    user: dict
    tags: frozenset[str] = field(default_factory=frozenset)


@dataclass
class RHyperedge:
    """One hyperedge (SPEC §8).

    - `joints`: `[(edge id, joint index, coef)]`.
    - `route`: `[(step, node id, site id)]`, step `site` or `wrap`.
    - `crank`, `slider`: `(node id, site id)`.
    - `tags`: immutable inherited type tags qualified from the root Space (SPEC §3.5).
    - other fields as the spec, numbers; `drive` an `RDrive` or `None`.
    """
    id: str
    type: str
    kind: str
    members: dict[str, str]
    features: dict
    user: dict
    joints: list = field(default_factory=list)
    ratio: Optional[float] = None
    offset: float = 0.0
    route: list = field(default_factory=list)
    crank: Optional[tuple] = None
    slider: Optional[tuple] = None
    rod_length: Optional[float] = None
    rest_length: Optional[float] = None
    stiffness: Optional[float] = None
    damping: Optional[float] = None
    limit: Optional[tuple] = None
    drive: Optional[RDrive] = None
    tags: frozenset[str] = field(default_factory=frozenset)


@dataclass
class RCollision:
    """Collision rules (SPEC §9): `groups` maps a qualified group to the groups it lists; `excluded` holds node-id
    pairs that never collide (exclusions and edges without `collide`)."""
    groups: dict[str, frozenset]
    excluded: set[frozenset]

    def groups_collide(self, a: str, b: str) -> bool:
        """Whether shapes in groups `a` and `b` collide (symmetric; `default` collides with everything)."""
        return "default" in (a, b) or b in self.groups.get(a, ()) or a in self.groups.get(b, ())


@dataclass
class Resolved:
    """A graph resolved to numbers.

    - `space`: `(name, hash)`.
    - `parameters`: every parameter's value, by qualified name.
    - `materials`: every material's numbers, by qualified name.
    - `nodes`, `edges`, `hyperedges`: in graph order.
    - `collision`: the collision rules.
    - `root`: the node the graph names as its root, or `None`.
    - `settings`: the space's scene-wide settings (SPEC §7.3): `integrator` (or `None`) and `coupling` (its set
      `solref`, `solimp`).
    """
    space: tuple[str, str]
    parameters: dict
    materials: dict[str, dict]
    nodes: dict[str, RNode]
    edges: dict[str, REdge]
    hyperedges: dict[str, RHyperedge]
    collision: RCollision
    root: Optional[str] = None
    settings: dict = field(default_factory=dict)

    def layout(self):
        """The tree layout of SPEC §11.2 (`layout.Layout`)."""
        from .layout import layout
        return layout(self)


# --- per-row values ------------------------------------------------------------------------------------------
# The resolver works on a group of rows at once: every node of one type, every edge of one type between two node
# types, across a batch of graphs. A value the same for every row is a plain Python value (float, tuple, Mat,
# dict, …), exactly what a one-graph resolve gives; a value that differs is a numpy array whose first axis is the
# row. So `isinstance(x, np.ndarray)` means "per row", and a compound value (a vector, a frame's R, a limit) is
# either all Python or one array.

_ATOMS = (float, int, str, bool, type(None))


def _rowwise(x) -> bool:
    return isinstance(x, np.ndarray)


def _any_rowwise(*xs) -> bool:
    return any(isinstance(x, np.ndarray) for x in xs)


def _uniform(values: list):
    """One Python value if every row has the same (same type too), else a per-row array (`object` if mixed)."""
    first = values[0]
    t = type(first)
    if all(type(v) is t and v == first for v in values):
        return first
    kinds = {type(v) for v in values}
    if kinds <= {int, float} or kinds <= {bool} or kinds <= {str}:
        return np.array(values)
    out = np.empty(len(values), dtype=object)
    for i, v in enumerate(values):
        out[i] = v
    return out


def _objects(values: list) -> np.ndarray:
    out = np.empty(len(values), dtype=object)
    for i, v in enumerate(values):
        out[i] = v
    return out


def _take(x, idx):
    """`x` at rows `idx`: arrays are indexed, Python values pass through, containers are taken item by item."""
    if type(x) in _ATOMS:
        return x
    if len(idx) == 1:  # one row: plain Python
        return _row(x, int(idx[0]))
    if isinstance(x, np.ndarray):
        return x[idx]
    if isinstance(x, dict):
        return {k: _take(v, idx) for k, v in x.items()}
    if isinstance(x, list) and x and not isinstance(x[0], (float, int, list)):
        return [_take(v, idx) for v in x]
    if isinstance(x, tuple) and any(isinstance(v, np.ndarray) for v in x):
        return tuple(_take(v, idx) for v in x)
    if _is_record(x):
        return type(x)(**{f.name: _take(getattr(x, f.name), idx) for f in dataclasses.fields(x)})
    return x


def _is_record(x) -> bool:
    return dataclasses.is_dataclass(x) and not isinstance(x, type)


def _row(x, i: int):
    """Row `i` of `x` as plain Python: 1-D → tuple, 2-D → list of lists, `object` entries as they are."""
    if type(x) in _ATOMS:
        return x
    if isinstance(x, np.ndarray):
        v = x[i]
        if isinstance(v, np.ndarray):
            return tuple(v.tolist()) if v.ndim == 1 else v.tolist()
        return v.item() if isinstance(v, np.generic) else v
    if isinstance(x, dict):
        return {k: _row(v, i) for k, v in x.items()}
    if isinstance(x, list):
        return [_row(v, i) for v in x]
    if isinstance(x, tuple):
        return tuple(_row(v, i) for v in x)
    if isinstance(x, RBody):
        b = type(x)(**{f.name: _row(getattr(x, f.name), i) for f in dataclasses.fields(x)})
        if b.mass is not None and b.mass.mass == 0 and not b.explicit:
            b.mass = None
        return b
    if _is_record(x):
        return type(x)(**{f.name: _row(getattr(x, f.name), i) for f in dataclasses.fields(x)})
    return x


def _plan(x):
    """A function `row -> row i of x` (`_row`, precomputed), or `None` when `x` holds no per-row value (every row
    is `x` itself, shared)."""
    if type(x) in _ATOMS:
        return None
    if isinstance(x, np.ndarray):
        if x.dtype == object:
            return lambda i: _row(x, i)
        return _list_rows(x)
    if isinstance(x, (list, tuple)):
        plans = [_plan(v) for v in x]
        if not any(plans):
            return None
        kind = type(x)
        return lambda i: kind(p(i) if p else v for p, v in zip(plans, x))
    if isinstance(x, dict):
        plans = {k: _plan(v) for k, v in x.items()}
        if not any(plans.values()):
            return None
        return lambda i: {k: (p(i) if p else x[k]) for k, p in plans.items()}
    if _is_record(x):
        names = [f.name for f in dataclasses.fields(x)]
        plans = {k: _plan(getattr(x, k)) for k in names}
        if not any(plans.values()):
            return None
        kind, fixed = type(x), {k: getattr(x, k) for k in names if plans[k] is None}
        live = [(k, p) for k, p in plans.items() if p is not None]
        if kind is RBody:
            shared = x.visual is x.collision  # no visual shapes of its own: a row keeps that

            def body(i):
                kw = {**fixed, **{k: p(i) for k, p in live}}
                if shared:
                    kw["visual"] = kw["collision"]
                b = kind(**kw)
                if b.mass is not None and b.mass.mass == 0 and not b.explicit:
                    b.mass = None
                return b
            return body
        return lambda i: kind(**fixed, **{k: p(i) for k, p in live})
    return None


def _list_rows(x: np.ndarray):
    """`_row` for a numeric array, read from one `tolist` made on first use (the same Python values, far cheaper
    than indexing numpy row by row)."""
    rows = None

    def row(i: int):
        nonlocal rows
        if rows is None:
            rows = x.tolist()
            if x.ndim == 2:
                rows = [tuple(r) for r in rows]
        return rows[i]
    return row


def _rows(rec):
    """`i -> a fresh copy of row i of rec` (sub-records holding no per-row value are shared between rows)."""
    plan = _plan(rec)
    return plan if plan is not None else (lambda i: copy.copy(rec))


def _stack(comps: list, n: Optional[int] = None):
    """Components (each Python or per-row) as one value: a tuple, or an `(n, k)` array."""
    if not _any_rowwise(*comps):
        return tuple(comps)
    n = n or next(len(c) for c in comps if isinstance(c, np.ndarray))
    return np.stack([c if isinstance(c, np.ndarray) else np.full(n, c, dtype=float) for c in comps], axis=-1)


# rigid-transform maths over Python or per-row values

def _mm(a, b):
    return matmul(a, b) if not _any_rowwise(a, b) else np.matmul(np.asarray(a, float), np.asarray(b, float))


def _mv(a, x):
    if not _any_rowwise(a, x):
        return mat_vec(a, x)
    return np.einsum("...ij,...j->...i", np.asarray(a, float), np.asarray(x, float))


def _T(a):
    return transpose(a) if not _rowwise(a) else np.swapaxes(a, -1, -2)


def _add(u, v):
    if not _any_rowwise(u, v):
        return tuple(a + b for a, b in zip(u, v))
    return np.asarray(u, float) + np.asarray(v, float)


def _tf_mul(a: Tf, b: Tf) -> Tf:
    if not _any_rowwise(a.R, a.p, b.R, b.p):
        return a * b
    return Tf(_mm(a.R, b.R), _add(_mv(a.R, b.p), a.p))


def _tf_inv(a: Tf) -> Tf:
    if not _any_rowwise(a.R, a.p):
        return a.inverse()
    Rt = _T(np.asarray(a.R, float)) if _rowwise(a.R) else transpose(a.R)
    return Tf(Rt, -np.asarray(_mv(Rt, a.p)))


def _rpy(v):
    if not _rowwise(v):
        return rpy_matrix(*v)
    r, p, y = v[:, 0], v[:, 1], v[:, 2]
    cr, sr, cp, sp, cy, sy = np.cos(r), np.sin(r), np.cos(p), np.sin(p), np.cos(y), np.sin(y)
    return np.stack([np.stack([cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr], -1),
                     np.stack([sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], -1),
                     np.stack([-sp, cp * sr, cp * cr], -1)], -2)


def _quat(v):
    if not _rowwise(v):
        return quat_matrix(*v)
    x, y, z, w = v[:, 0], v[:, 1], v[:, 2], v[:, 3]
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
                     np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
                     np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2)


def _zero_rotation(joints: list[RJoint], terminal_position: Vec = (0.0, 0.0, 0.0)) -> Tf:
    """Bake hinge offsets into a zero-pose rotation and the joints' axes for motion from that pose.

    - `joints`: resolved joints in series; their axes are updated in place, in the common parent port/world frame.
    - `terminal_position`: the last anchor joint's pivot; edge joints all pivot at the parent port origin.

    Returns the reference rotation preceding the declared mate or anchor frame, scalar or per row.
    """
    rotation, position, changed = I3, terminal_position, False
    for k, j in enumerate(joints):
        if k == len(joints) - 1 and changed:
            position = _mv(rotation, terminal_position)
        axis = j.axis
        if changed:
            if axis is not None:
                j.axis = _mv(rotation, axis)
            if j.axes is not None:
                j.axes = [_mv(rotation, a) for a in j.axes]
        if j.type in ("revolute", "continuous") and np.any(np.asarray(j.zero_offset) != 0):
            half = np.asarray(j.zero_offset) / 2
            a = np.asarray(axis)
            q = _stack([*(a[..., k] * np.sin(half) for k in range(3)), np.cos(half)])
            rotation = _mm(rotation, _quat(q))
            changed = True
    return Tf(rotation, position)


# mass properties over per-row values (Python values go through `inertia`, which they match exactly)

def _np_primitive(kind: str, dims: dict, density, n: int) -> M.MassProps:
    def f(v):
        a = np.asarray(v, float)
        return a if _rowwise(v) else np.broadcast_to(a, (n,) + a.shape)

    d = f(density)
    z = np.zeros((n, 3))
    if kind in ("box", "ellipsoid"):
        x, y, h = f(dims["size" if kind == "box" else "radii"]).T
        if kind == "box":
            m = d * x * y * h
            I = np.stack([m * (y * y + h * h) / 12, m * (x * x + h * h) / 12, m * (x * x + y * y) / 12], -1)
        else:
            m = d * 4 / 3 * math.pi * x * y * h
            I = np.stack([m * (y * y + h * h) / 5, m * (x * x + h * h) / 5, m * (x * x + y * y) / 5], -1)
        return M.MassProps(m, z, _diag(I))
    if kind == "sphere":
        r = f(dims["radius"])
        m = d * 4 / 3 * math.pi * r ** 3
        return M.MassProps(m, z, _diag(np.stack([0.4 * m * r * r] * 3, -1)))
    r, h = f(dims["radius"]), f(dims["length"])
    mc = d * math.pi * r * r * h
    if kind == "cylinder":
        side = mc * (3 * r * r + h * h) / 12
        return M.MassProps(mc, z, _diag(np.stack([side, side, mc * r * r / 2], -1)))
    if kind != "capsule":
        raise ValueError(f"no solid formula for {kind!r}")
    ms = d * 4 / 3 * math.pi * r ** 3
    cap_side = ms * (0.4 * r * r) / 2 * 2 - ms * (3 * r / 8) ** 2 + ms * (h / 2 + 3 * r / 8) ** 2
    side = mc * (3 * r * r + h * h) / 12 + cap_side
    return M.MassProps(mc + ms, z, _diag(np.stack([side, side, mc * r * r / 2 + 0.4 * ms * r * r], -1)))


def _diag(d: np.ndarray) -> np.ndarray:
    out = np.zeros(d.shape[:-1] + (3, 3))
    out[..., 0, 0], out[..., 1, 1], out[..., 2, 2] = d[..., 0], d[..., 1], d[..., 2]
    return out


def _np_mass(mp: M.MassProps, n: int) -> M.MassProps:
    """`mp` as `(n,)`, `(n, 3)`, `(n, 3, 3)` arrays."""
    return M.MassProps(np.broadcast_to(np.asarray(mp.mass, float), (n,)),
                       np.broadcast_to(np.asarray(mp.com, float), (n, 3)),
                       np.broadcast_to(np.asarray(mp.inertia, float), (n, 3, 3)))


def _np_transformed(mp: M.MassProps, tf: Tf, n: int) -> M.MassProps:
    R = np.broadcast_to(np.asarray(tf.R, float), (n, 3, 3))
    com = np.einsum("nij,nj->ni", R, mp.com) + np.asarray(tf.p, float)
    return M.MassProps(mp.mass, com, R @ mp.inertia @ np.swapaxes(R, -1, -2))


def _np_combine(parts: list, n: int) -> M.MassProps:
    """`inertia.combine` row by row; a row whose total mass is 0 comes back with mass 0 (no mass)."""
    m = np.zeros(n)
    for p in parts:
        m = m + p.mass
    safe = np.where(m == 0, 1.0, m)
    com = np.zeros((n, 3))
    for p in parts:
        com = com + p.mass[:, None] * p.com
    com = com / safe[:, None]
    out = np.zeros((n, 3, 3))
    eye = np.eye(3)
    for p in parts:
        d = p.com - com
        dd = (d * d).sum(-1)
        out = out + (p.inertia + p.mass[:, None, None] * (dd[:, None, None] * eye - d[:, :, None] * d[:, None, :]))
    return M.MassProps(m, com, out)


def _np_scale_inertial(rule: str, mp: M.MassProps, scale, n: int) -> M.MassProps:
    mp = _np_mass(mp, n)
    if rule == "none":
        return mp
    s = np.broadcast_to(np.asarray(scale, float), (n, 3))
    I = mp.inertia
    tr = np.trace(I, axis1=-2, axis2=-1)
    second = tr[:, None, None] / 2 * np.eye(3) - I
    k = s.prod(-1) if rule == "uniform-density" else np.ones(n)
    s2 = k[:, None, None] * s[:, :, None] * second * s[:, None, :]
    tr2 = np.trace(s2, axis1=-2, axis2=-1)
    return M.MassProps(k * mp.mass, s * mp.com, tr2[:, None, None] * np.eye(3) - s2)


# --- evaluation ----------------------------------------------------------------------------------------------

class Report:
    """Collects problems. `space_mode` keeps only syntax, name and type failures (math at defaults is fine)."""

    def __init__(self, space_mode: bool = False):
        self.problems: list[Problem] = []
        self._seen: set = set()
        self.space_mode = space_mode
        self.deferred_values = set()

    def add(self, where: str, message: str, kind: str = "rule") -> None:
        if self.space_mode and kind == "math":
            return
        if self.space_mode and kind == "rule" and any(
                path == where or path.startswith(where + "/") or where.startswith(path + "/")
                for path in self.deferred_values):
            return  # a rule derived from unavailable graph-dependent geometry
        p = Problem(where, message, {"kind": kind})
        if p not in self._seen:
            self._seen.add(p)
            self.problems.append(p)


class _Ev:
    """Evaluates fields of one group of `n` rows against `scope`; failures go to `rep` at `where` + the field's path,
    each row's message headed by its label.

    - `scope`: `{name: value}`, each Python (every row) or a per-row array.
    - `label`: one label for every row, or one per row.
    A scope with no per-row value is evaluated once, in plain Python, as for a single graph.
    """

    def __init__(self, scope: dict, rep: Report, where: str, label: Union[str, list] = "", n: int = 1):
        self.scope, self.rep, self.where, self.n = scope, rep, where, n
        self.labels = label if isinstance(label, list) else [label] * n
        self.uniform = not any(isinstance(v, np.ndarray) for v in scope.values())

    def fail(self, path, msg, kind: str = "rule", rows=None):
        """Report `msg` (text, or `row -> text`) for `rows` (default: every row)."""
        w = self.where + pointer(*path)
        for i in (range(self.n) if rows is None else rows):
            self.rep.add(w, f"{self.labels[int(i)]}{msg(int(i)) if callable(msg) else msg}", kind)

    def raw(self, v, path):
        """A field's value: Python, `_BAD`, or `(per-row array, bad-row mask)`."""
        if not X.is_expr(v):
            return v
        if self.rep.space_mode:
            try:
                reads = X.field_names(v)
                if any(name.split(".")[0] in getattr(self.rep, "deferred", {"graph", "measurements"}) for name in reads):
                    self.rep.deferred_values.add(self.where + pointer(*path))
                    return _BAD
            except X.ExprError as e:
                self.fail(path, str(e), e.kind)
                return _BAD
        if self.uniform:
            try:
                return X.value(v, self.scope)
            except X.ExprError as e:
                self.fail(path, str(e), e.kind)
                return _BAD
        vals, errs = X.value_many(v, self.scope, self.n)
        bad = np.zeros(self.n, dtype=bool)
        for i, e in errs.items():
            self.fail(path, str(e), e.kind, [i])
            bad[i] = True
        return vals, bad

    def num(self, v, path, default=None, nonneg: bool = False):
        if v is None:
            return default
        if type(v) is float and not (nonneg and v < 0):  # the common case: a literal
            return v
        r = self.raw(v, path)
        fill = 0.0 if default is None else default
        if r is _BAD:
            return fill
        if not isinstance(r, tuple):
            if isinstance(r, bool) or not isinstance(r, (int, float)):
                self.fail(path, f"needs a number, got {r!r}", "type")
                return fill
            if nonneg and r < 0:
                self.fail(path, f"must be >= 0, got {r}")
            return float(r)
        vals, bad = r
        if vals.dtype.kind not in "fiu":
            ok = np.zeros(self.n, dtype=bool)
            for i in np.flatnonzero(~bad):
                x = vals[i]
                x = x.item() if isinstance(x, np.generic) else x
                if isinstance(x, bool) or not isinstance(x, (int, float)):
                    self.fail(path, f"needs a number, got {x!r}", "type", [i])
                else:
                    ok[i] = True
            out = np.array([float(vals[i]) if ok[i] else fill for i in range(self.n)])
        else:
            out = vals.astype(float)
            out[bad] = fill
        if nonneg:
            neg = np.flatnonzero((out < 0) & ~bad)
            if len(neg):
                self.fail(path, lambda i: f"must be >= 0, got {out[i].item()}", rows=neg)
        return out

    def restitution(self, v, path):
        r = self.num(v, path)
        if r is None:
            return r
        out = np.flatnonzero(~((0 <= np.asarray(r)) & (np.asarray(r) <= 1)).reshape(-1))
        if len(out):
            self.fail(path, lambda i: f"must lie in [0, 1], got {_row(r, i)}", rows=out if _rowwise(r) else None)
        return r

    def vec(self, v, n: int, path, default=None):
        if v is None:
            return default
        if all(type(c) is float for c in v):
            return tuple(v)
        return _stack([self.num(c, (*path, i)) for i, c in enumerate(v)], self.n)

    def text(self, v, path):
        if v is None:
            return None
        r = self.raw(v, path)
        if r is _BAD:
            return ""
        if not isinstance(r, tuple):
            if not isinstance(r, str):
                self.fail(path, f"needs a string, got {r!r}", "type")
                return ""
            return r
        vals, bad = r
        out = []
        for i in range(self.n):
            x = vals[i].item() if isinstance(vals[i], np.generic) else vals[i]
            if bad[i]:
                out.append("")
            elif not isinstance(x, str):
                self.fail(path, f"needs a string, got {x!r}", "type", [i])
                out.append("")
            else:
                out.append(x)
        return _uniform(out)

    def boolean(self, v, path, default=None):
        if v is None:
            return default
        r = self.raw(v, path)
        if r is _BAD:
            return bool(default)
        if not isinstance(r, tuple):
            if not isinstance(r, bool):
                self.fail(path, f"needs a bool, got {r!r}", "type")
                return bool(default)
            return r
        vals, bad = r
        out = []
        for i in range(self.n):
            x = vals[i].item() if isinstance(vals[i], np.generic) else vals[i]
            if not bad[i] and not isinstance(x, bool):
                self.fail(path, f"needs a bool, got {x!r}", "type", [i])
            out.append(bool(default) if bad[i] or not isinstance(x, bool) else x)
        return _uniform(out)

    def bare(self, text: str, path) -> np.ndarray:
        """A bare boolean expression (`where`, constraints). Returns the rows where it is false (failures, which
        are reported, are not false)."""
        false = np.zeros(self.n, dtype=bool)
        if self.rep.space_mode:
            try:
                if any(name.split(".")[0] in getattr(self.rep, "deferred", {"graph", "measurements"})
                       for name in X.names(X.parse(text))):
                    return false
            except X.ExprError as e:
                self.fail(path, str(e), e.kind)
                return false
        if self.uniform:
            try:
                r = X.evaluate(X.parse(text), self.scope, text)
            except X.ExprError as e:
                self.fail(path, str(e), e.kind)
                return false
            if not isinstance(r, bool):
                self.fail(path, f"{text!r} needs to be a bool, got {r!r}", "type")
                return false
            false[:] = r is False
            return false
        try:
            vals, errs = X.evaluate_many(X.parse(text), self.scope, self.n, text)
        except X.ExprError as e:
            self.fail(path, str(e), e.kind)
            return false
        for i, e in errs.items():
            self.fail(path, str(e), e.kind, [i])
        for i in range(self.n):
            if i in errs:
                continue
            x = vals[i].item() if isinstance(vals[i], np.generic) else vals[i]
            if not isinstance(x, bool):
                self.fail(path, f"{text!r} needs to be a bool, got {x!r}", "type", [i])
            else:
                false[i] = not x
        return false

    def unit(self, v, path, default=None):
        a = self.vec(v, 3, path, default)
        if a is None:
            return None
        if not _rowwise(a):
            n = math.sqrt(sum(c * c for c in a))
            if n == 0.0:
                self.fail(path, "axis is zero")
                return (1.0, 0.0, 0.0)
            return tuple(c / n for c in a)
        norm = np.sqrt((a * a).sum(-1))
        zero = norm == 0.0
        if zero.any():
            self.fail(path, "axis is zero", rows=np.flatnonzero(zero))
        out = a / np.where(zero, 1.0, norm)[:, None]
        out[zero] = (1.0, 0.0, 0.0)
        return out

    def frame(self, f: Optional[Frame], path) -> Tf:
        if f is None:
            return Tf()
        p = self.vec(f.xyz, 3, (*path, "xyz"), (0.0, 0.0, 0.0))
        if f.rpy is not None:
            return Tf(_rpy(self.vec(f.rpy, 3, (*path, "rpy"))), p)
        if f.quat is not None:
            q = self.vec(f.quat, 4, (*path, "quat"))
            if not _rowwise(q):
                if abs(math.sqrt(sum(c * c for c in q)) - 1.0) > 1e-6:
                    self.fail((*path, "quat"), "quaternion must have unit norm")
                    return Tf(p=p)
                return Tf(quat_matrix(*q), p)
            bad = np.abs(np.sqrt((q * q).sum(-1)) - 1.0) > 1e-6
            R = _quat(q)
            if bad.any():
                self.fail((*path, "quat"), "quaternion must have unit norm", rows=np.flatnonzero(bad))
                R[bad] = np.eye(3)
            return Tf(R, p)
        return Tf(p=p)

    def limit(self, v, path, spherical: bool):
        if v is None:
            return None
        if spherical:
            return self.num(v, path)
        if not isinstance(v, list):
            self.fail(path, "needs [lo, hi]", "type")
            return None
        lim = self.vec(v, 2, path)
        if not _rowwise(lim):
            lo, hi = lim
            if lo > hi:
                self.fail(path, f"lo {lo} > hi {hi}")
            return lo, hi
        bad = np.flatnonzero(lim[:, 0] > lim[:, 1])
        if len(bad):
            self.fail(path, lambda i: f"lo {lim[i, 0].item()} > hi {lim[i, 1].item()}", rows=bad)
        return lim

    def obj(self, o, path, nonneg=()) -> Optional[dict]:
        """A small object of numbers (gains, friction, …) with its absent fields left out."""
        if o is None:
            return None
        out = {}
        for k, v in vars(o).items():
            if v is None:
                continue
            out[k] = self.vec(v, len(v), (*path, k)) if isinstance(v, list) else self.num(v, (*path, k),
                                                                                          nonneg=k in nonneg)
        return out

    def sub(self, rows: np.ndarray) -> "_Ev":
        """This evaluator for `rows` only."""
        return _Ev(_take(self.scope, rows), self.rep, self.where, [self.labels[int(i)] for i in rows], len(rows))


def domain_problem(f: Feature, v) -> Optional[str]:
    """Why `v` is outside feature `f`'s domain, or `None`."""
    t = f.type
    if t == "real" and (isinstance(v, bool) or not isinstance(v, (int, float))):
        return f"{v!r} is not a real"
    if t == "integer" and (isinstance(v, bool) or not isinstance(v, int)) and not (
            isinstance(v, float) and v.is_integer()):
        return f"{v!r} is not an integer"
    if t in ("real", "integer"):
        if f.values is not None and v not in f.values:
            return f"{v!r} is not one of {f.values}"
        if f.min is not None and v < f.min or f.max is not None and v > f.max:
            return f"{v!r} is outside [{f.min}, {f.max}]"
    if t == "bool" and not isinstance(v, bool):
        return f"{v!r} is not a bool"
    if t == "string" and not isinstance(v, str):
        return f"{v!r} is not a string"
    if t == "enum" and v not in (f.values or []):
        return f"{v!r} is not one of {f.values}"
    if t == "anchor" and v not in (f.values or {}):
        return f"{v!r} is not an anchor option ({', '.join(f.values or {})})"
    return None


def feature_values(decl: Optional[dict], given: Optional[dict], shared: Optional[dict], rep: Optional[Report],
                   where: str, label: str = "") -> dict:
    """Every declared feature's value for one element (SPEC §10), checking what the graph sets at `where`."""
    decl, given, shared = decl or {}, given or {}, shared or {}
    out = {}
    for name, f in decl.items():
        out[name] = f.value if f.fixed else shared.get(name, f.default) if f.shared else given.get(name, f.default)
    if rep is not None:
        for name, v in given.items():
            f = decl.get(name)
            w = where + pointer(name)
            if f is None:
                rep.add(w, f"{label}no feature {name!r}")
            elif f.fixed:
                rep.add(w, f"{label}{name!r} is fixed")
            elif f.shared:
                rep.add(w, f"{label}{name!r} is shared: set it in the graph's shared")
            elif (msg := domain_problem(f, v)) is not None:
                rep.add(w, f"{label}{msg}")
    return out


def params_scope(ctx: Ctx, params: dict) -> dict:
    """Parameter values as `ctx` reads them (`name`, `alias.name`)."""
    return {l: v for q, v in params.items() if (l := ctx.local(q)) is not None}


def _each(ids, fmt):
    """`fmt(id)` for one id (Python) or each of per-row ids."""
    return fmt(ids) if not _rowwise(ids) else _uniform([fmt(i) for i in ids.tolist()])


def _rows_where(cond):
    """Rows where `cond` (a Python bool, or a per-row mask) holds: `None` for every row, `[]` for none."""
    if not _rowwise(cond):
        return None if cond else []
    return np.flatnonzero(cond)


def _check(ev: "_Ev", cond, path, msg, kind: str = "rule") -> None:
    rows = _rows_where(cond)
    if rows is None or len(rows):
        ev.fail(path, msg, kind, rows)


class _Nodes:
    """The nodes of one node type across a batch: `rec` is an `RNode` whose values are Python (every row) or
    per-row arrays; `feats` each row's feature values; `cols` the same as one value or array per feature."""

    def __init__(self, qual: str, ids: list, gidx: np.ndarray, feats: list, cols: dict):
        self.type, self.ids, self.gidx, self.feats, self.cols = qual, ids, gidx, feats, cols
        self.id = _uniform(ids)
        self.rec: Optional[RNode] = None
        self.user: set = set()
        self.anchors: dict[str, tuple[np.ndarray, RAnchor]] = {}
        self.merge_rigid: list = [True] * len(ids)
        self._plan = None
        self._static = None

    def __len__(self):
        return len(self.ids)

    def take(self, idx):
        """The nodes at rows `idx`, as `edge` and `hyperedge` read them."""
        r = self.rec
        if len(self) == 1:  # a group of one holds Python values only
            return SimpleNamespace(type=self.type, id=self.id, features=self.cols, ports=r.ports, drives=r.drives,
                                   sites=r.sites)
        if self._static is None:
            self._static = (_plan(r.ports) is None, _plan(r.drives) is None)
        return SimpleNamespace(type=self.type, id=_take(self.id, idx), features=_take(self.cols, idx),
                               ports=r.ports if self._static[0] else _take(r.ports, idx),
                               drives=r.drives if self._static[1] else _take(r.drives, idx), sites=r.sites)

    def row(self, i: int) -> RNode:
        if self._plan is None:
            one = len(self) == 1  # a group of one holds Python values only: its record is the row
            self._plan = (lambda i: self.rec) if one else _rows(self.rec)
            self._anchor_plans = {opt: (rows, (lambda i, a=a: a) if one else _rows(a))
                                  for opt, (rows, a) in self.anchors.items()}
        n = self._plan(i)
        n.id, n.features = self.ids[i], self.feats[i]
        n.user = {k: n.features[k] for k in self.user}
        n.merge_rigid = self.merge_rigid[i]
        for opt, (rows, a) in self._anchor_plans.items():
            hit = np.flatnonzero(rows == i)
            if len(hit):
                n.anchor = a(int(hit[0]))
        return n


class _Edges:
    """The edges of one edge type between two node types (and ports) across a batch; as `_Nodes`."""

    def __init__(self, qual: str, ids: list, gidx: np.ndarray, feats: list, cols: dict):
        self.type, self.ids, self.gidx, self.feats, self.cols = qual, ids, gidx, feats, cols
        self.id = _uniform(ids)
        self.rec: Optional[REdge] = None
        self.user: set = set()
        self.parents: list = []
        self.children: list = []
        self._plan = None

    def __len__(self):
        return len(self.ids)

    def take(self, idx):
        if len(self) == 1:
            return SimpleNamespace(type=self.type, id=self.id, features=self.cols, joints=self.rec.joints)
        return SimpleNamespace(type=self.type, id=_take(self.id, idx), features=_take(self.cols, idx),
                               joints=self.rec.joints)

    def row(self, i: int) -> REdge:
        if self._plan is None:
            self._plan = (lambda i: self.rec) if len(self) == 1 else _rows(self.rec)
        e = self._plan(i)
        e.id, e.parent, e.child, e.features = self.ids[i], self.parents[i], self.children[i], self.feats[i]
        e.user = {k: e.features[k] for k in self.user}
        return e


class _Hyper:
    """The hyperedges of one type and member types across a batch; as `_Nodes`."""

    def __init__(self, qual: str, ids: list, gidx: np.ndarray, feats: list, members: list):
        self.type, self.ids, self.gidx, self.feats, self.members = qual, ids, gidx, feats, members
        self.rec: Optional[RHyperedge] = None
        self.user: set = set()
        self._plan = None

    def __len__(self):
        return len(self.ids)

    def row(self, i: int) -> RHyperedge:
        if self._plan is None:
            self._plan = (lambda i: self.rec) if len(self) == 1 else _rows(self.rec)
        h = self._plan(i)
        h.id, h.members, h.features = self.ids[i], dict(self.members[i]), self.feats[i]
        h.user = {k: h.features[k] for k in self.user}
        return h


def _columns(decl: Optional[dict], feats: list) -> dict:
    return {name: _uniform([f[name] for f in feats]) for name in (decl or {})}


class Resolver:
    """Evaluates the elements of one registry, a group of rows at a time. Used for graphs and, at defaults, for the
    space check.

    - `params`: every parameter's value, Python or per graph.
    - `glabels`: each graph's problem prefix (empty for a single graph).
    """

    def __init__(self, reg: Registry, params: dict, rep: Report, glabels: Optional[list] = None):
        self.reg, self.params, self.rep = reg, params, rep
        self.glabels = glabels or [""]
        self._materials: dict[str, dict] = {}
        st = reg.root.space.settings
        mj = st.mujoco if st is not None else None
        self.default_material: Optional[str] = None
        if st is not None and st.material is not None:
            self.default_material = reg.root.q(st.material)
            if self.default_material not in reg.materials:
                rep.add(pointer("space", "settings", "material"), f"unknown material {st.material!r}")
                self.default_material = None
        self.joint_mujoco = {k: (tuple(v) if isinstance(v, list) else v)
                             for k, v in vars(mj.joint).items() if v is not None} if mj and mj.joint else {}
        self.settings = {"integrator": mj.integrator if mj else None,
                         "coupling": {k: tuple(v) for k, v in vars(mj.coupling).items() if v is not None}
                         if mj and mj.coupling else {}}
        self.merge_rigid_default = st.merge_rigid_default if st and st.merge_rigid_default is not None else True

    def where(self, ctx: Ctx, *parts) -> str:
        return ctx.where + pointer(*parts)

    def scope(self, ctx: Ctx, gidx) -> dict:
        scope = _take(params_scope(ctx, self.params), gidx)
        if hasattr(self, "programs"):
            contexts = [self.programs[int(g)].context(ctx) for g in gidx]
            scope["__cdrf_context__"] = contexts[0] if len(contexts) == 1 else np.array(contexts, dtype=object)
        return scope

    def material(self, qual: str) -> dict:
        """A material's numbers, Python or per graph."""
        if qual not in self._materials:
            mat, ctx = self.reg.materials[qual]
            ev = _Ev(self.scope(ctx, np.arange(len(self.glabels))), self.rep, self.where(ctx, "materials", ctx.local(qual)),
                     list(self.glabels), len(self.glabels))
            m = self._materials[qual] = {
                "density": ev.num(mat.density, ("density",), nonneg=True),
                "friction": ev.obj(mat.friction, ("friction",), nonneg=("static", "dynamic", "torsional", "rolling")),
                "restitution": ev.restitution(mat.restitution, ("restitution",)),
                "contact": ev.obj(mat.contact, ("contact",), nonneg=("stiffness", "damping")),
                "margin": ev.num(mat.margin, ("margin",), nonneg=True),
                "mujoco": ev.obj(mat.mujoco, ("mujoco",)) or {},
                "vsim": ev.obj(mat.vsim, ("vsim",), nonneg=("roughness",)) or {},
                "elastic": ev.obj(mat.elastic, ("elastic",), nonneg=("youngs_modulus", "damping"))}
            el = m["elastic"]
            if el is not None:
                pr = np.asarray(el.get("poisson_ratio", 0))
                _check(ev, ~((-1 < pr) & (pr < 0.5)) if _rowwise(el.get("poisson_ratio")) else not -1 < pr < 0.5,
                       ("elastic", "poisson_ratio"), "must lie in (-1, 0.5)")
        return self._materials[qual]

    # --- drives and joints ------------------------------------------------------------------------------------

    def drive(self, ev: _Ev, d: Drive, path, name: str) -> RDrive:
        r = RDrive(name, d.control,
                   gear=ev.num(d.gear, (*path, "gear"), 1.0),
                   effort=ev.num(d.effort, (*path, "effort"), nonneg=True),
                   velocity=ev.num(d.velocity, (*path, "velocity"), nonneg=True),
                   action_range=ev.limit(d.action_range, (*path, "action_range"), False),
                   time_constant=ev.num(d.time_constant, (*path, "time_constant"), 0.0, nonneg=True),
                   gains=ev.obj(d.gains, (*path, "gains"), nonneg=("kp", "kd", "ki")),
                   pneumatic=ev.obj(d.pneumatic, (*path, "pneumatic")),
                   muscle=ev.obj(d.muscle, (*path, "muscle")),
                   adhesion=ev.obj(d.adhesion, (*path, "adhesion")),
                   axis=ev.unit(d.axis, (*path, "axis")),
                   limit=ev.limit(d.limit, (*path, "limit"), not isinstance(d.limit, list)),
                   dynamics={k: ev.num(v, (*path, "dynamics", k)) for k, v in _present(d.dynamics).items()
                             if v is not None},
                   zero_offset=ev.num(d.zero_offset, (*path, "zero_offset")))
        if isinstance(d.transmission, str) or d.transmission is None:
            r.transmission = "joint"
        else:
            r.transmission = {"site": d.transmission.site,
                              "direction": ev.unit(d.transmission.direction, (*path, "transmission", "direction"),
                                                   (0.0, 0.0, 1.0))}
        if d.gains is not None and d.control not in ("position", "velocity"):
            ev.fail((*path, "gains"), f"gains need control position or velocity, not {d.control}")
        for block in ("pneumatic", "muscle", "adhesion"):
            if (getattr(d, block) is not None) != (d.control == block):
                ev.fail((*path, block), f"`{block}` goes with control {block}, and only with it")
        return r

    def joint(self, ev: _Ev, j: Joint, path, name, drive: Optional[RDrive], driver, axis_map, initial) -> RJoint:
        """One joint for every row. `name`, `driver`: Python or per row; `initial`: `None`, or each row's start
        from the graph (`None` where it gives none)."""
        t = j.type
        if j.axis is not None:
            axis = ev.unit(j.axis, (*path, "axis"))
        elif drive is not None and drive.axis is not None and axis_map is not None:
            axis = _mv(axis_map, drive.axis)
        else:
            axis = None
        if t in ("revolute", "continuous", "prismatic") and axis is None:
            ev.fail(path, lambda i: f"{t} joint {_row(name, i)} has no axis (its own or its drive's)")
            axis = (1.0, 0.0, 0.0)
        axes = None if j.axes is None else [ev.unit(a, (*path, "axes", i)) for i, a in enumerate(j.axes)]
        lim = ev.limit(j.limit, (*path, "limit"), t == "spherical")
        if lim is None and drive is not None and t != "continuous":
            lim = drive.limit
        if lim is None and t == "revolute":
            ev.fail(path, lambda i: f"{t} joint {_row(name, i)} has no limit (its own or its drive's)")
        if t == "continuous":
            lim = None
        own = {k: ev.num(v, (*path, "dynamics", k)) for k, v in _present(j.dynamics).items() if v is not None}
        dyn = {k: own.get(k, (drive.dynamics if drive else {}).get(k, 0.0)) for k in _DYN}
        init = None if j.initial is None else ev.vec(j.initial, 0, (*path, "initial")) \
            if isinstance(j.initial, list) else ev.num(j.initial, (*path, "initial"))
        if initial is not None:
            init = _uniform([g if g is not None else _row(init, i) for i, g in enumerate(initial)])
        mj = {**self.joint_mujoco, **(ev.obj(j.mujoco, (*path, "mujoco")) or {})}
        offset = ev.num(j.zero_offset, (*path, "zero_offset"))
        if offset is None and drive is not None:
            offset = drive.zero_offset
        if offset is not None and t not in ("revolute", "continuous"):
            ev.fail((*path, "zero_offset"), "zero_offset is only valid on revolute and continuous joints")
        return RJoint(name, t, driver, axis, axes, lim, dyn, init, mj, 0.0 if offset is None else offset)

    def driver(self, ev: _Ev, spec: str, path, roles: dict) -> tuple[Optional[RDrive], Any]:
        """Resolve a joint's `driver` (`role`, `role.drive` or `none`) against the nodes playing `roles`."""
        if spec == "none":
            return None, None
        role, _, name = spec.partition(".")
        name = name or "main"
        node = roles.get(role)
        if node is None:
            ev.fail((*path, "driver"), f"driver {spec!r}: no role {role!r} here")
            return None, None
        d = node.drives.get(name)
        if d is None:
            ev.fail((*path, "driver"), f"driver {spec!r}: node type {node.type} has no drive {name!r}")
            return None, None
        if d.control == "adhesion" or d.transmission != "joint":
            ev.fail((*path, "driver"), f"drive {name!r} acts on its own node; no joint may name it")
        who = (node.id, name) if not _rowwise(node.id) else _objects([(i, name) for i in node.id.tolist()])
        return d, who

    # --- nodes ------------------------------------------------------------------------------------------------

    def shape(self, ev: _Ev, ctx: Ctx, s: Union[CollisionShape, VisualShape], path, scale, collision: bool,
              gidx) -> RShape:
        kind, g = s.geometry
        gp = (*path, kind)
        frame = ev.frame(s.frame, (*path, "frame"))
        if kind == "box":
            dims = {"size": ev.vec(g.size, 3, (*gp, "size"))}
        elif kind == "ellipsoid":
            dims = {"radii": ev.vec(g.radii, 3, (*gp, "radii"))}
        elif kind == "sphere":
            dims = {"radius": ev.num(g.radius, (*gp, "radius"), nonneg=True)}
        elif kind in ("cylinder", "capsule"):
            dims = {"radius": ev.num(g.radius, (*gp, "radius"), nonneg=True),
                    "length": ev.num(g.length, (*gp, "length"), nonneg=True)}
        else:
            p = ev.text(g.path, (*gp, "path"))
            assets = ctx.space.assets or {}
            missing = [i for i in range(ev.n) if (x := _row(p, i)) and x not in assets]
            if missing:
                ev.fail((*gp, "path"), lambda i: f"mesh {_row(p, i)!r} is not listed in assets",
                        rows=None if not _rowwise(p) else missing)
            # the body scale acts in node axes; in the mesh's own axes it is Rᵀ D R, which must stay diagonal
            if not _any_rowwise(scale, frame.R):
                D = [[scale[r] if r == c else 0.0 for c in range(3)] for r in range(3)]
                local = matmul(matmul(transpose(frame.R), D), frame.R)
                if any(abs(local[r][c]) > 1e-9 for r in range(3) for c in range(3) if r != c):
                    ev.fail((*path, "frame"), "a non-uniform body scale on a rotated mesh shears it")
                mscale = tuple(local[i][i] for i in range(3))
                fp = tuple(s_ * c for s_, c in zip(scale, frame.p))
            else:
                R = np.broadcast_to(np.asarray(frame.R, float), (ev.n, 3, 3))
                S = np.broadcast_to(np.asarray(scale, float), (ev.n, 3))
                local = np.swapaxes(R, -1, -2) @ (S[:, :, None] * R)
                off = np.abs(local - _diag(np.diagonal(local, axis1=-2, axis2=-1))).max((-2, -1)) > 1e-9
                _check(ev, off, (*path, "frame"), "a non-uniform body scale on a rotated mesh shears it")
                mscale = np.diagonal(local, axis1=-2, axis2=-1).copy()
                fp = S * np.asarray(frame.p, float)
            dims = {"path": p, "convex": g.convex or "hull", "scale": mscale, "unscaled": frame}
            frame = Tf(frame.R, fp)
        shape_base = ctx.base
        if kind == "mesh":
            shape_base = _uniform([ctx.asset_base(_row(dims["path"], i)) for i in range(ev.n)])
        elif not collision and s.texture is not None:
            shape_base = ctx.asset_base(s.texture)
        r = RShape(kind, dims, frame, base=shape_base)
        if collision:
            mat = None
            if s.material is not None:
                q = ctx.q(s.material)
                if q not in self.reg.materials:
                    ev.fail((*path, "material"), f"unknown material {s.material!r}")
                else:
                    mat, r.material = _take(self.material(q), gidx), q
            elif self.default_material is not None:
                mat, r.material = _take(self.material(self.default_material), gidx), self.default_material
            r.density = ev.num(s.density, (*path, "density"), nonneg=True) if s.density is not None else (
                mat or {}).get("density")
            if ev.rep.space_mode and s.density is None and r.material is not None:
                owner = self.reg.materials[r.material][1]
                origin = self.where(owner, "materials", owner.local(r.material), "density")
                if origin in ev.rep.deferred_values:
                    ev.rep.deferred_values.add(ev.where + pointer(*path, "density"))
            r.friction = ev.obj(s.friction, (*path, "friction")) if s.friction is not None else (mat or {}).get(
                "friction")
            r.restitution = ev.restitution(s.restitution, (*path, "restitution")) if s.restitution is not None else (
                mat or {}).get("restitution")
            r.contact = ev.obj(s.contact, (*path, "contact")) if s.contact is not None else (mat or {}).get("contact")
            r.margin = ev.num(s.margin, (*path, "margin"), nonneg=True) if s.margin is not None else (
                mat or {}).get("margin")
            r.mujoco = {**(mat or {}).get("mujoco", {}), **(ev.obj(s.mujoco, (*path, "mujoco")) or {})}
            r.vsim = {**(mat or {}).get("vsim", {}), **(ev.obj(s.vsim, (*path, "vsim"), nonneg=("roughness",)) or {})}
            if s.group is not None:
                r.group = ctx.q(s.group)
                if r.group not in self.reg.collision_groups:
                    ev.fail((*path, "group"), f"unknown collision group {s.group!r}")
        else:
            r.color = None if s.color is None else tuple(float(c) for c in s.color)
            r.texture = s.texture
            if s.texture is not None and s.texture not in (ctx.space.assets or {}):
                ev.fail((*path, "texture"), f"texture {s.texture!r} is not listed in assets")
        return r

    def _mesh_mass(self, ev: _Ev, s: RShape, scale, path):
        """A mesh shape's mass, Python or per row (each distinct row computed once)."""
        n = ev.n
        if not _any_rowwise(s.base, s.dims["path"], s.dims["unscaled"].R, s.dims["unscaled"].p, scale, s.density):
            return M.mesh(s.base / s.dims["path"], s.dims["convex"], s.dims["unscaled"], scale, s.density)
        m, com, I = np.zeros(n), np.zeros((n, 3)), np.zeros((n, 3, 3))
        seen: dict = {}
        for i in range(n):
            p, fr, sc, d = _row(s.dims["path"], i), _row(s.dims["unscaled"], i), _row(scale, i), _row(s.density, i)
            base = _row(s.base, i)
            if base is None:
                ev.fail(path, "mesh mass needs the file's directory (read it from a path)", rows=[i])
                continue
            key = (base, p, repr(fr.R), fr.p, sc, d)
            if key not in seen:
                try:
                    seen[key] = M.mesh(base / p, s.dims["convex"], fr, sc, d) if d else None
                except (ValueError, OSError) as e:
                    ev.fail(path, str(e), rows=[i])
                    seen[key] = None
            if seen[key] is not None:
                m[i], com[i], I[i] = seen[key].mass, seen[key].com, seen[key].inertia
        return M.MassProps(m, com, I)

    def body(self, ev: _Ev, ctx: Ctx, b: Body, path, gidx) -> RBody:
        n = ev.n
        if b.deformable is not None:
            d, dp = b.deformable, (*path, "deformable")
            q = ctx.q(d.material)
            mat = _take(self.material(q), gidx) if q in self.reg.materials else None
            if mat is None:
                ev.fail((*dp, "material"), f"unknown material {d.material!r}")
            elif mat["elastic"] is None:
                ev.fail((*dp, "material"), f"material {d.material!r} has no `elastic`, which a deformable needs")
            rd = RDeformable(d.kind, q, (mat or {}).get("elastic") or {}, (mat or {}).get("density"),
                             mesh=d.mesh, thickness=ev.num(d.thickness, (*dp, "thickness"), nonneg=True),
                             length=ev.num(d.length, (*dp, "length"), nonneg=True),
                             radius=ev.num(d.radius, (*dp, "radius"), nonneg=True), segments=d.segments)
            if d.mesh is not None and d.mesh not in (ctx.space.assets or {}):
                ev.fail((*dp, "mesh"), f"mesh {d.mesh!r} is not listed in assets")
            mass = None
            if d.kind == "cable" and (_rowwise(rd.density) or rd.density):  # a cylinder along +x from the origin
                dims = {"radius": rd.radius, "length": rd.length}
                tf = Tf(rpy_matrix(0.0, math.pi / 2, 0.0), _stack([np.asarray(rd.length) / 2, 0.0, 0.0], n)
                        if _rowwise(rd.length) else (rd.length / 2, 0.0, 0.0))
                if not _any_rowwise(rd.density, rd.radius, rd.length):
                    mass = M.transformed(M.primitive("cylinder", dims, rd.density), tf)
                else:
                    mass = _np_transformed(_np_primitive("cylinder", dims, rd.density, n), tf, n)
            vis = [self.shape(ev, ctx, s, (*path, "visual", i), (1.0, 1.0, 1.0), False, gidx)
                   for i, s in enumerate(b.visual or [])]
            return RBody([], vis, mass, False, deformable=rd)
        scale = ev.vec(b.scale, 3, (*path, "scale"), (1.0, 1.0, 1.0))
        col = [self.shape(ev, ctx, s, (*path, "collision", i), scale, True, gidx)
               for i, s in enumerate(b.collision or [])]
        vis = [self.shape(ev, ctx, s, (*path, "visual", i), scale, False, gidx)
               for i, s in enumerate(b.visual or [])] if b.visual is not None else col
        if b.inertial is not None:
            i, ip = b.inertial, (*path, "inertial")
            t = i.inertia
            vals = [ev.num(getattr(t, k), (*ip, "inertia", k), 0.0) for k in
                    ("ixx", "iyy", "izz", "ixy", "ixz", "iyz")] if t else [0.0] * 6
            mass_ = ev.num(i.mass, (*ip, "mass"), nonneg=True)
            com = ev.vec(i.com, 3, (*ip, "com"), (0.0, 0.0, 0.0))
            rule = b.scaling or "none"
            if not _any_rowwise(*vals, mass_, com, scale):
                mp = M.MassProps(mass_, com, M.tensor(*vals))
                return RBody(col, vis, M.scale_inertial(rule, mp, scale), True, scale)
            v = [np.broadcast_to(np.asarray(x, float), (n,)) for x in vals]
            tens = np.stack([np.stack([v[0], v[3], v[4]], -1), np.stack([v[3], v[1], v[5]], -1),
                             np.stack([v[4], v[5], v[2]], -1)], -2)
            mp = M.MassProps(np.broadcast_to(np.asarray(mass_, float), (n,)),
                             np.broadcast_to(np.asarray(com, float), (n, 3)), tens)
            return RBody(col, vis, _np_scale_inertial(rule, mp, scale, n), True, scale)
        parts, rowwise = [], False
        for k, s in enumerate(col):
            if s.density is None or (not _rowwise(s.density) and not s.density):
                continue
            try:
                if s.kind == "mesh":
                    if s.base is None:
                        ev.fail((*path, "collision", k), "mesh mass needs the file's directory (read it from a path)")
                        continue
                    mp = self._mesh_mass(ev, s, scale, (*path, "collision", k))
                elif not _any_rowwise(s.density, s.frame.R, s.frame.p, *s.dims.values()):
                    mp = M.transformed(M.primitive(s.kind, s.dims, s.density), s.frame)
                else:
                    mp = _np_transformed(_np_primitive(s.kind, s.dims, s.density, n), s.frame, n)
            except (ValueError, OSError) as e:
                ev.fail((*path, "collision", k), str(e))
                continue
            rowwise |= _rowwise(mp.mass)
            parts.append(mp)
        if not rowwise:
            mass = M.combine(parts) if parts and sum(p.mass for p in parts) > 0 else None
            if col and mass is None:
                ev.fail(path, "collision shapes but no mass: give a density, a material with one, or an inertial")
            return RBody(col, vis, mass, False, scale)
        mass = _np_combine([p if _rowwise(p.mass) else _np_mass(p, n) for p in parts], n)
        _check(ev, mass.mass == 0, path,
               "collision shapes but no mass: give a density, a material with one, or an inertial")
        return RBody(col, vis, mass, False, scale)

    def nodes(self, qual: str, ids: list, feats: list, labels: list, gidx) -> _Nodes:
        """Every node of type `qual` in a batch: `ids`, `feats` (each node's feature values), `labels` and `gidx`
        (each node's graph) per row."""
        nt, ctx = self.reg.node_types[qual]
        group = _Nodes(qual, ids, gidx, feats, _columns(nt.features, feats))
        n = len(ids)
        ev = _Ev({**self.scope(ctx, gidx), **group.cols}, self.rep, self.where(ctx, "node_types", ctx.local(qual)),
                 labels, n)
        ports = {p: ev.frame(f, ("ports", p)) for p, f in (nt.ports or {}).items()}
        sites = {}
        for sid, s in (nt.sites or {}).items():
            sp = ("sites", sid)
            sensor = None
            if s.sensor is not None:
                sensor = {"kind": s.sensor.kind, "noise": ev.num(s.sensor.noise, (*sp, "sensor", "noise"), 0.0, True)}
                if s.sensor.fov is not None:
                    sensor["fov"] = ev.num(s.sensor.fov, (*sp, "sensor", "fov"))
                if s.sensor.resolution is not None:
                    sensor["resolution"] = tuple(s.sensor.resolution)
                if s.sensor.max_range is not None:
                    sensor["max_range"] = ev.num(s.sensor.max_range, (*sp, "sensor", "max_range"), nonneg=True)
            wrap = None
            if s.wrap is not None:
                k = "sphere" if s.wrap.sphere is not None else "cylinder"
                g = getattr(s.wrap, k)
                wrap = (k, {"radius": ev.num(g.radius, (*sp, "wrap", k, "radius"), nonneg=True),
                            **({"length": ev.num(g.length, (*sp, "wrap", k, "length"), nonneg=True)}
                               if k == "cylinder" else {})})
            sites[sid] = RSite(ev.frame(s.frame, sp), sensor, wrap)
        drives = {d: self.drive(ev, x, ("drives", d), d) for d, x in (nt.drives or {}).items()}
        for d, x in drives.items():
            if isinstance(x.transmission, dict) and x.transmission["site"] not in sites:
                ev.fail(("drives", d, "transmission", "site"), f"no site {x.transmission['site']!r}")
        body = None if nt.body is None else self.body(ev, ctx, nt.body, ("body",), gidx)
        group.user = self.reg.user_features("node", qual, nt.features)
        group.rec = RNode(group.id, qual, {}, {}, ports, sites, drives, body, None,
                          tags=frozenset(ctx.q(tag) for tag in nt.tags or ()))
        af = (nt.features or {}).get("anchor")
        if af is not None and af.type != "anchor":
            ev.fail(("features", "anchor"), "the feature `anchor` must have type anchor")
        elif af is not None:
            opts = [f.get("anchor") for f in feats]
            for opt in dict.fromkeys(opts):
                a = (af.values or {}).get(opt)
                if a is None:
                    continue
                rows = np.array([i for i, o in enumerate(opts) if o == opt])
                sub = ev.sub(rows) if len(rows) < n else ev
                group.anchors[opt] = (rows, self.anchor(sub, group.take(rows), opt, a,
                                                        ("features", "anchor", "values", opt)))
        return group

    def node(self, nid: str, qual: str, feats: dict, label: str = "") -> RNode:
        """One node, as a group of one."""
        return self.nodes(qual, [nid], [feats], [label], np.zeros(1, dtype=int)).row(0)

    def anchor(self, ev: _Ev, node, opt: str, a, path) -> RAnchor:
        F = ev.frame(a.frame, (*path, "frame"))
        joints = []
        for k, j in enumerate(a.joints):
            jp = (*path, "joints", k)
            if j.driver.split(".")[0] not in ("self", "none"):
                ev.fail((*jp, "driver"), f"an anchor joint's driver is self, self.<drive> or none, not {j.driver!r}")
                d, who = None, None
            else:
                d, who = self.driver(ev, j.driver, jp, {"self": node})
            joints.append(self.joint(ev, j, jp, _each(node.id, lambda i: f"{i}.anchor/{k}"), d, who, F.R, None))
        return RAnchor(opt, _tf_mul(_zero_rotation(joints, F.p), Tf(F.R)), joints)

    # --- edges and hyperedges ---------------------------------------------------------------------------------

    def edges(self, qual: str, ids: list, ports: tuple, initial: list, pn, cn, feats: list, labels: list,
              gidx) -> _Edges:
        """Every edge of type `qual` between one parent and one child node type (and port pair) in a batch.

        - `ports`: `(parent port, child port)`.
        - `initial`: each edge's `initial` from the graph, or `None`.
        - `pn`, `cn`: the parent and child nodes, row by row (`_Nodes.take`, or a single `RNode`).
        """
        et, ctx = self.reg.edge_types[qual]
        group = _Edges(qual, ids, gidx, feats, _columns(et.features, feats))
        scope = {**self.scope(ctx, gidx), **group.cols,
                 **{f"parent.{k}": v for k, v in pn.features.items()},
                 **{f"child.{k}": v for k, v in cn.features.items()}}
        ev = _Ev(scope, self.rep, self.where(ctx, "edge_types", ctx.local(qual)), labels, len(ids))
        pp, cp = ports
        Pp, Pc = pn.ports.get(pp, Tf()), cn.ports.get(cp, Tf())
        mate = ev.frame(et.mate, ("mate",))
        to_joint = {"child": _mm(mate.R, _T(Pc.R)), "parent": _T(Pp.R)}
        joints = []
        for k, j in enumerate(et.joints or []):
            jp = ("joints", k)
            d, who = self.driver(ev, j.driver, jp, {"parent": pn, "child": cn})
            role = j.driver.split(".")[0]
            given = [(x or [])[k] if k < len(x or []) else None for x in initial]
            joints.append(self.joint(ev, j, jp, _each(group.id, lambda e: f"{e}/{k}"), d, who, to_joint.get(role),
                                     given if any(g is not None for g in given) else None))
        comp = None
        if et.compliance is not None:
            comp = {"stiffness": ev.vec(et.compliance.stiffness, 6, ("compliance", "stiffness")),
                    "damping": ev.vec(et.compliance.damping, 6, ("compliance", "damping"), (0.0,) * 6)}
        group.user = self.reg.user_features("edge", qual, et.features)
        zero = _tf_mul(_tf_mul(Pp, _tf_mul(_zero_rotation(joints), mate)), _tf_inv(Pc))
        group.rec = REdge(group.id, qual, pn.id, pp, cn.id, cp, mate, joints, zero,
                          comp, bool(et.collide), {}, {}, frozenset(ctx.q(tag) for tag in et.tags or ()))
        return group

    def edge(self, eid: str, e: Edge, pnode: RNode, cnode: RNode, feats: dict, label: str = "") -> REdge:
        """One edge, as a group of one."""
        g = self.edges(e.type, [eid], e.ports, [e.initial], pnode, cnode, [feats], [label], np.zeros(1, dtype=int))
        g.parents, g.children = [e.parent], [e.child]
        return g.row(0)

    def hyperedges(self, qual: str, ids: list, members: list, roles: dict, feats: list, labels: list,
                   gidx) -> _Hyper:
        """Every hyperedge of type `qual` with one set of member types in a batch.

        - `members`: each hyperedge's `{role: member id}`.
        - `roles`: `{role: member}`, the members row by row (`take`, or a single `RNode` / `REdge`), `None` where
          missing.
        """
        ht, ctx = self.reg.hyperedge_types[qual]
        group = _Hyper(qual, ids, gidx, feats, members)
        cols = _columns(ht.features, feats)
        scope = {**self.scope(ctx, gidx), **cols}
        for role, el in roles.items():
            if el is not None:
                scope.update({f"{role}.{k}": v for k, v in el.features.items()})
        ev = _Ev(scope, self.rep, self.where(ctx, "hyperedge_types", ctx.local(qual)), labels, len(ids))
        group.user = self.reg.user_features("hyperedge", qual, ht.features)
        mid = {role: _uniform([m.get(role) for m in members]) for role in ht.members}
        h = RHyperedge(_uniform(ids), qual, ht.kind, {}, {}, {},
                       tags=frozenset(ctx.q(tag) for tag in ht.tags or ()))

        def site(ref: str, path):
            candidates = [(role, ref[len(role) + 1:]) for role, member in ht.members.items()
                          if member.node is not None and ref.startswith(role + ".")]
            matches = [(role, sid) for role, sid in candidates
                       if roles.get(role) is not None and sid in roles[role].sites]
            if len(matches) > 1:
                ev.fail(path, f"{ref!r}: ambiguous role and site path")
                return None
            if not candidates:
                ev.fail(path, f"{ref!r}: no matching node role")
                return None
            role, sid = matches[0] if matches else max(candidates, key=lambda item: len(item[0]))
            n = roles.get(role)
            if n is not None and sid not in n.sites:
                ev.fail(path, f"{ref!r}: node type {n.type} has no site {sid!r}")
            return mid.get(role), sid

        for k, j in enumerate(ht.joints or []):
            jp = ("joints", k)
            m = ht.members.get(j.member)
            if m is None or m.edge is None:
                ev.fail((*jp, "member"), f"{j.member!r} is not an edge role")
                continue
            idx = j.index or 0
            e = roles.get(j.member)
            if e is not None and idx >= len(e.joints):
                ev.fail((*jp, "index"), lambda i: f"edge {_row(e.id, i)} has {len(e.joints)} joints, no index {idx}")
            h.joints.append((mid.get(j.member), idx, ev.num(j.coef, (*jp, "coef"))))
        for k, step in enumerate(ht.route or []):
            ref = step.site or step.wrap
            got = site(ref, ("route", k))
            if got is not None and step.wrap is not None:
                n = roles.get(ref[:-(len(got[1]) + 1)])
                if n is not None and got[1] in n.sites and n.sites[got[1]].wrap is None:
                    ev.fail(("route", k), f"{ref!r} has no wrap surface")
            if step.wrap is not None and not (0 < k < len(ht.route) - 1 and ht.route[k - 1].site
                                              and ht.route[k + 1].site):
                ev.fail(("route", k), f"wrap {ref!r} needs a site just before and just after it")
            h.route.append(("site" if step.site else "wrap", *(got or (None, None))))
        h.crank = None if ht.crank is None else site(ht.crank, ("crank",))
        h.slider = None if ht.slider is None else site(ht.slider, ("slider",))
        if ht.kind == "coupling":
            h.ratio = ev.num(ht.ratio, ("ratio",), 1.0)
            _check(ev, np.asarray(h.ratio) == 0 if _rowwise(h.ratio) else h.ratio == 0, ("ratio",), "must not be 0",
                   "math")
        if ht.kind == "slider_crank":
            h.rod_length = ev.num(ht.rod_length, ("rod_length",), 1.0, nonneg=True)
            _check(ev, h.rod_length == 0, ("rod_length",), "must not be 0", "math")
        h.offset = ev.num(ht.offset, ("offset",), 0.0)
        for k in ("rest_length", "stiffness", "damping"):
            setattr(h, k, ev.num(getattr(ht, k), (k,), nonneg=True))
        if ht.kind == "spatial_tendon" and h.rest_length is None and h.stiffness is not None:
            _check(ev, h.stiffness != 0 if _rowwise(h.stiffness) else bool(h.stiffness), ("stiffness",),
                   "a spatial tendon with stiffness needs a rest_length", "math")
        h.limit = ev.limit(ht.limit, ("limit",), False)
        h.drive = None if ht.drive is None else self.drive(ev, ht.drive, ("drive",), "main")
        group.rec = h
        return group

    def hyperedge(self, hid: str, qual: str, members: dict[str, str], feats: dict, nodes: dict, edges: dict,
                  label: str = "") -> RHyperedge:
        """One hyperedge, as a group of one."""
        ht = self.reg.hyperedge_types[qual][0]
        roles = {role: (nodes.get(mid) if ht.members[role].node is not None else edges.get(mid))
                 for role, mid in members.items() if role in ht.members}
        return self.hyperedges(qual, [hid], [members], roles, [feats], [label], np.zeros(1, dtype=int)).row(0)


# --- graphs --------------------------------------------------------------------------------------------------

def _check_couplings(hyper: dict[str, RHyperedge], rep: Report, label: str = "", gw: str = "") -> None:
    """Report couplings that can't hold together (SPEC §10.1): a joint coupled to itself, one that follows two
    joints, and loops."""
    leaders: dict[tuple, list] = {}  # follower → [(coupling id, leader)], joints as (edge id, index)
    for hid, h in hyper.items():
        if h.kind != "coupling" or len(h.joints) != 2 or any(e is None for e, _, _ in h.joints):
            continue
        a, b = ((e, k) for e, k, _ in h.joints)
        where, name = gw + pointer("hyperedges", hid), f"{b[0]}/{b[1]}"
        if a == b:
            rep.add(where, f"{label}coupling {hid!r} couples joint {name} to itself")
            continue
        if b in leaders:
            rep.add(where, f"{label}couplings {leaders[b][0][0]!r} and {hid!r} both lead joint {name}")
        leaders.setdefault(b, []).append((hid, a))

    def above(j) -> set:
        """Every joint that leads `j`, directly or through others."""
        seen, todo = set(), [j]
        while todo:
            for _, a in leaders.get(todo.pop(), ()):
                if a not in seen:
                    seen.add(a)
                    todo.append(a)
        return seen

    up = {j: above(j) for j in leaders}
    loops: dict[frozenset, list] = {}  # the joints that lead each other → the couplings between them
    for b, lead in leaders.items():
        loop = frozenset(j for j in up[b] if b in up.get(j, ()))
        for hid, a in lead:
            if a in loop:
                loops.setdefault(loop, []).append(hid)
    for ids in loops.values():
        rep.add(gw + pointer("hyperedges", ids[0]), f"{label}couplings {', '.join(map(repr, ids))} form a loop")


def _port_matches(pattern: str, port: str) -> bool:
    import re
    p = pattern
    return bool(re.fullmatch(p[3:], port)) if p.startswith("re:") else p == port


def graph_root(graph: Graph, reg: Registry) -> tuple[Optional[str], Optional[str]]:
    """The selected root and any failure, without creating nodes or changing the graph."""
    nodes = graph.nodes or {}
    root = graph.root
    if root is None and reg.root.space.default_root is not None:
        default = reg.root.space.default_root
        matches = [nid for nid, node in nodes.items() if node.type == default]
        if len(matches) != 1:
            return None, (f"default root type {default!r} matches {len(matches)} nodes; "
                          "specify graph.root explicitly")
        root = matches[0]
    if root is not None:
        if root not in nodes:
            return root, f"no node {root!r}"
        entry = reg.node_types.get(nodes[root].type)
        if entry is not None and not entry[0].root:
            return root, f"node {root!r} ({nodes[root].type}) is not of a root type"
    return root, None



def _graph_space(doc: CDRF, g: Graph, gw: str, search) -> tuple[Optional[CDRF], list[Problem]]:
    """The document holding graph `g`'s space (`doc` itself, or one `search` finds), and the problems finding it.
    `gw`: the graph's pointer."""
    from .hashing import space_hash
    if doc.space is not None:
        probs = []
        if g.space.name != doc.space.name:
            probs.append(Problem(gw + "/space/name", f"names {g.space.name!r}; the file's space is "
                                                     f"{doc.space.name!r}"))
        h = space_hash(doc.space)
        if g.space.hash != h:
            probs.append(Problem(gw + "/space/hash", f"the file's space hashes to {h}"))
        return doc, probs
    found = find_space(g.space, doc.base, search)
    if found is None or found.space is None:
        return None, [Problem(gw + "/space", f"space {g.space.name!r} {g.space.hash} not found")]
    h = space_hash(found.space)
    if h != g.space.hash:
        return None, [Problem(gw + "/space/hash", f"the space found hashes to {h}")]
    return found, []


def graph_names(doc: CDRF, names: Optional[Iterable[str]] = None) -> list[str]:
    """`names` as a list, checked against `doc.graphs`; every graph when `None`."""
    graphs = doc.graphs or {}
    if names is None:
        if not graphs:
            raise ValueError("the document has no graph to resolve")
        return list(graphs)
    names = list(names)
    missing = [n for n in names if n not in graphs]
    if missing:
        raise KeyError(f"no graph {', '.join(map(repr, missing))}")
    return names


@dataclass
class ResolvedBatch:
    """Many graphs of one space, resolved together. `batch[i]` is graph `i`'s `Resolved`, built on first use.

    The numbers live in groups, one per element type (and, for edges, per parent and child node type and port
    pair), each covering every graph of the batch. In a group, a value the same for every row is a plain Python
    value; one that differs is a numpy array whose first axis is the row (a vector `(n, 3)`, a rotation
    `(n, 3, 3)`). `rec` holds them in the shape of `RNode` / `REdge` / `RHyperedge`.

    - `space`: `(name, hash)`.
    - `parameters`: each graph's parameter values.
    - `materials`: every material's numbers, Python or per graph.
    - `nodes`, `edges`, `hyperedges`: the groups (`type`, `ids`, `gidx` the graph of each row, `feats`, `rec`). A
      single graph is resolved in groups of one, all plain Python.
    - `order`: per graph, `(nodes, edges, hyperedges)`, each `{id: (group, row)}` in graph order.
    - `collision`: per graph; `root`: per graph; `settings`: the space's scene-wide settings.
    """
    space: tuple[str, str]
    parameters: list[dict]
    materials: dict[str, dict]
    nodes: list[_Nodes]
    edges: list[_Edges]
    hyperedges: list[_Hyper]
    order: list[tuple[dict, dict, dict]]
    collision: list[RCollision]
    root: list[Optional[str]]
    settings: dict
    _views: dict = field(default_factory=dict, repr=False)

    def __len__(self) -> int:
        return len(self.order)

    def __getitem__(self, i: int) -> Resolved:
        if i < 0:
            i += len(self)
        if i not in self._views:
            ns, es, hs = self.order[i]
            self._views[i] = Resolved(
                self.space, self.parameters[i], {q: _row(m, i) for q, m in self.materials.items()},
                {nid: g.row(r) for nid, (g, r) in ns.items()}, {eid: g.row(r) for eid, (g, r) in es.items()},
                {hid: g.row(r) for hid, (g, r) in hs.items()}, self.collision[i], self.root[i], self.settings)
        return self._views[i]

    def __iter__(self):
        return (self[i] for i in range(len(self)))


def _chunks(rows: dict, single: bool):
    """`(key, rows)` per group: a key's rows together, or, for a single graph, one by one (plain Python beats
    numpy on a handful of rows)."""
    for key, rs in rows.items():
        if not single:
            yield key, rs
        else:
            for r in rs:
                yield key, [r]


def _resolve_many(doc: CDRF, names: Optional[Iterable[str]] = None, search: Iterable = (),
                  check_space: bool = True, check_constraints: bool = True) -> tuple[Optional[ResolvedBatch], list]:
    from .hashing import space_hash
    from .validate import space_problems
    names = graph_names(doc, names)
    G = len(names)
    graphs: list[Graph] = [doc.graphs[n] for n in names]
    gw = [pointer("graphs", n) for n in names]
    glabels = [f"graph {n!r}: " if G > 1 else "" for n in names]
    probs, sdoc, h0 = [], None, None
    for i, graph in enumerate(graphs):
        if sdoc is not None and graph.space.hash == h0 and graph.space.name == sdoc.space.name:
            continue
        sd, ps = _graph_space(doc, graph, gw[i], search)
        probs += [Problem(p.pointer, glabels[i] + p.message) for p in ps]
        if sd is None:
            return None, probs
        if sdoc is None:
            sdoc, h0 = sd, space_hash(sd.space)
        elif space_hash(sd.space) != h0:
            return None, probs + [Problem(gw[i] + "/space", f"{glabels[i]}a batch resolves graphs of one space")]
    reg = load(sdoc.space, sdoc.base, search)
    if check_space:
        sp = space_problems(reg, sdoc.graphs)
        if sp:
            return None, probs + sp
    rep = Report()
    for p in probs:
        rep.add(p.pointer, p.message)

    # parameters
    plist = []
    for g, (graph, lab) in enumerate(zip(graphs, glabels)):
        params = {}
        for q, (f, ctx) in reg.parameters.items():
            params[q] = f.value if f.fixed else (graph.parameters or {}).get(q, f.default)
        for q, v in (graph.parameters or {}).items():
            w = gw[g] + pointer("parameters", q)
            if q in reg.groups or q in reg.references:
                kind = "group" if q in reg.groups else reg.references[q][0].type + " reference"
                rep.add(w, f"{lab}{q!r} is a {kind}, not a value")
            elif q not in reg.parameters:
                rep.add(w, f"{lab}no parameter {q!r}")
            elif reg.parameters[q][0].fixed:
                rep.add(w, f"{lab}{q!r} is fixed")
            elif (m := domain_problem(reg.parameters[q][0], v)) is not None:
                rep.add(w, f"{lab}{m}")
        plist.append(params)
        for q, vals in (graph.shared or {}).items():
            w = gw[g] + pointer("shared", q)
            decl = (reg.node_types.get(q) or reg.edge_types.get(q) or reg.hyperedge_types.get(q) or (None,))[0]
            if decl is None:
                rep.add(w, f"{lab}no type {q!r}")
                continue
            for name, v in vals.items():
                f = (decl.features or {}).get(name)
                if f is None or not f.shared:
                    rep.add(w + pointer(name), f"{lab}{name!r} is not a shared feature of {q}")
                elif (m := domain_problem(f, v)) is not None:
                    rep.add(w + pointer(name), f"{lab}{m}")
    params = {q: _uniform([p[q] for p in plist]) for q in reg.parameters}
    R = Resolver(reg, params, rep, glabels)
    from .program import GraphProgram
    R.programs = [GraphProgram(reg, graph, values) for graph, values in zip(graphs, plist)]

    # nodes, grouped by type
    rows: dict[str, list] = {}
    for g, graph in enumerate(graphs):
        shared = graph.shared or {}
        for nid, n in (graph.nodes or {}).items():
            w = gw[g] + pointer("nodes", nid)
            if n.type not in reg.node_types:
                rep.add(w + "/type", f"{glabels[g]}no node type {n.type!r}")
                continue
            nt = reg.node_types[n.type][0]
            feats = feature_values(nt.features, n.features, shared.get(n.type), rep, w + "/features", glabels[g])
            rows.setdefault(n.type, []).append((g, nid, feats, n.merge_rigid))
    node_groups: list[_Nodes] = []
    where: list[dict] = [{} for _ in range(G)]  # graph → node id → (group, row)
    for q, rs in _chunks(rows, G == 1):
        grp = R.nodes(q, [r[1] for r in rs], [r[2] for r in rs], [f"{glabels[r[0]]}node {r[1]!r}: " for r in rs],
                      np.array([r[0] for r in rs]))
        grp.merge_rigid = [m if m is not None else R.merge_rigid_default for *_, m in rs]
        node_groups.append(grp)
        for i, r in enumerate(rs):
            where[r[0]][r[1]] = (grp, i)
    node_order = [{nid: where[g][nid] for nid in (graph.nodes or {}) if nid in where[g]}
                  for g, graph in enumerate(graphs)]

    roots = []
    for g, graph in enumerate(graphs):
        root, error = graph_root(graph, reg)
        roots.append(root)
        if error:
            rep.add(gw[g] + pointer("root"), glabels[g] + error)

    # edges, grouped by type, end types and ports
    erows: dict[tuple, list] = {}
    for g, graph in enumerate(graphs):
        lab, nodes, used, shared = glabels[g], where[g], {}, graph.shared or {}
        for eid, e in (graph.edges or {}).items():
            w = gw[g] + pointer("edges", eid)
            ok = True
            if e.type not in reg.edge_types:
                rep.add(w + "/type", f"{lab}no edge type {e.type!r}")
                ok = False
            for end, port in (("parent", e.ports[0]), ("child", e.ports[1])):
                nid = getattr(e, end)
                if nid not in (graph.nodes or {}):
                    rep.add(w + f"/{end}", f"{lab}no node {nid!r}")
                    ok = False
                elif nid in nodes and port not in nodes[nid][0].rec.ports:
                    rep.add(w + f"/{end}_port", f"{lab}node {nid!r} ({nodes[nid][0].type}) has no port {port!r}")
                    ok = False
                else:
                    if (nid, port) in used:
                        rep.add(w, f"{lab}port {nid}.{port} already carries edge {used[(nid, port)]!r}")
                    used[(nid, port)] = eid
            if not ok or e.parent not in nodes or e.child not in nodes:
                continue
            et, ctx = reg.edge_types[e.type]
            pg, cg = nodes[e.parent][0], nodes[e.child][0]
            pt, ct = pg.type, cg.type
            if pt not in reg.quiet_match(ctx, et.parent, "node"):
                rep.add(w + "/parent", f"{lab}edge type {e.type} doesn't take parent type {pt}")
                ok = False
            if ct not in reg.quiet_match(ctx, et.child, "node"):
                rep.add(w + "/child", f"{lab}edge type {e.type} doesn't take child type {ct}")
                ok = False
            if not _port_matches(et.parent_port, e.ports[0]):
                rep.add(w + "/parent_port", f"{lab}edge type {e.type} doesn't take parent port {e.ports[0]!r}")
                ok = False
            if not _port_matches(et.child_port, e.ports[1]):
                rep.add(w + "/child_port", f"{lab}edge type {e.type} doesn't take child port {e.ports[1]!r}")
                ok = False
            feats = feature_values(et.features, e.features, shared.get(e.type), rep, w + "/features", lab)
            if ok:
                if e.initial is not None and len(e.initial) != len(et.joints or []):
                    rep.add(gw[g] + pointer("edges", eid, "initial"), f"{lab}{len(e.initial)} entries; the edge type has "
                                                           f"{len(et.joints or [])} joints")
                erows.setdefault((e.type, pg, cg, e.ports), []).append((g, eid, e, feats))
    edge_groups: list[_Edges] = []
    ewhere: list[dict] = [{} for _ in range(G)]
    for (q, pg, cg, ports), rs in _chunks(erows, G == 1):
        et, ctx = reg.edge_types[q]
        prow = np.array([where[g][e.parent][1] for g, _, e, _ in rs])
        crow = np.array([where[g][e.child][1] for g, _, e, _ in rs])
        pn, cn = pg.take(prow), cg.take(crow)
        labels = [f"{glabels[g]}edge {eid!r}: " for g, eid, *_ in rs]
        gidx = np.array([r[0] for r in rs])
        if et.where is not None:
            scope = {**R.scope(ctx, gidx), **_columns(et.features, [r[3] for r in rs]),
                     **{f"parent.{k}": v for k, v in pn.features.items()},
                     **{f"child.{k}": v for k, v in cn.features.items()}}
            false = _Ev(scope, rep, R.where(ctx, "edge_types", ctx.local(q)), labels, len(rs)).bare(et.where,
                                                                                                   ("where",))
            for i in np.flatnonzero(false):
                g, eid = rs[i][0], rs[i][1]
                rep.add(gw[g] + pointer("edges", eid), f"{glabels[g]}edge type {q}'s `where` ({et.where}) is false "
                                                        f"here")
            if false.any():
                keep = np.flatnonzero(~false)
                rs, prow, crow, gidx = [rs[i] for i in keep], prow[keep], crow[keep], gidx[keep]
                labels = [labels[i] for i in keep]
                if not rs:
                    continue
                pn, cn = pg.take(prow), cg.take(crow)
        grp = R.edges(q, [r[1] for r in rs], ports, [r[2].initial for r in rs], pn, cn, [r[3] for r in rs], labels,
                      gidx)
        grp.parents, grp.children = [r[2].parent for r in rs], [r[2].child for r in rs]
        edge_groups.append(grp)
        for i, r in enumerate(rs):
            ewhere[r[0]][r[1]] = (grp, i)
    edge_order = [{eid: ewhere[g][eid] for eid in (graph.edges or {}) if eid in ewhere[g]}
                  for g, graph in enumerate(graphs)]

    # hyperedges, grouped by type and member types
    hrows: dict[tuple, list] = {}
    for g, graph in enumerate(graphs):
        lab, shared = glabels[g], graph.shared or {}
        for hid, h in (graph.hyperedges or {}).items():
            w = gw[g] + pointer("hyperedges", hid)
            if h.type not in reg.hyperedge_types:
                rep.add(w + "/type", f"{lab}no hyperedge type {h.type!r}")
                continue
            ht, ctx = reg.hyperedge_types[h.type]
            ok = True
            if set(h.members) != set(ht.members):
                rep.add(w + "/members", f"{lab}roles {sorted(h.members)}; type {h.type} has {sorted(ht.members)}")
                ok = False
            key = []
            for role, mid in h.members.items():
                m = ht.members.get(role)
                if m is None:
                    continue
                if m.node is not None:
                    n = where[g].get(mid)
                    if mid not in (graph.nodes or {}):
                        rep.add(w + f"/members/{role}", f"{lab}no node {mid!r}")
                        ok = False
                    elif n is not None and n[0].type not in reg.quiet_match(ctx, m.node, "node"):
                        rep.add(w + f"/members/{role}", f"{lab}role {role} doesn't take node type {n[0].type}")
                        ok = False
                    key.append((role, "node", id(n[0]) if n else None))
                else:
                    e = ewhere[g].get(mid)
                    if mid not in (graph.edges or {}):
                        rep.add(w + f"/members/{role}", f"{lab}no edge {mid!r}")
                        ok = False
                    elif e is not None and e[0].type not in reg.quiet_match(ctx, m.edge, "edge"):
                        rep.add(w + f"/members/{role}", f"{lab}role {role} doesn't take edge type {e[0].type}")
                        ok = False
                    key.append((role, "edge", id(e[0]) if e else None))
            feats = feature_values(ht.features, h.features, shared.get(h.type), rep, w + "/features", lab)
            if ok:
                hrows.setdefault((h.type, tuple(sorted(key))), []).append((g, hid, h, feats))
    hyper_groups: list[_Hyper] = []
    hwhere: list[dict] = [{} for _ in range(G)]
    for (q, key), rs in _chunks(hrows, G == 1):
        ht = reg.hyperedge_types[q][0]
        roles = {}
        for role, kind, gid in key:
            if gid is None:
                roles[role] = None
                continue
            look = where if kind == "node" else ewhere
            idx = np.array([look[g][h.members[role]][1] for g, _, h, _ in rs])
            roles[role] = look[rs[0][0]][rs[0][2].members[role]][0].take(idx)
        grp = R.hyperedges(q, [r[1] for r in rs], [r[2].members for r in rs], roles, [r[3] for r in rs],
                           [f"{glabels[g]}hyperedge {hid!r}: " for g, hid, *_ in rs], np.array([r[0] for r in rs]))
        hyper_groups.append(grp)
        for i, r in enumerate(rs):
            hwhere[r[0]][r[1]] = (grp, i)
    hyper_order = [{hid: hwhere[g][hid] for hid in (graph.hyperedges or {}) if hid in hwhere[g]}
                   for g, graph in enumerate(graphs)]
    for g in range(G):
        if hyper_order[g]:
            _check_couplings({hid: grp.row(r) for hid, (grp, r) in hyper_order[g].items()}, rep, glabels[g], gw[g])

    # Every constraint uses the same graph program, including structured results.
    from .program import constraint_problems
    for g, program in enumerate(R.programs if check_constraints else []):
        for problem in constraint_problems(program, gw[g], glabels[g]):
            if problem not in rep.problems:
                rep.problems.append(problem)

    # collision
    groups = {q: frozenset("world" if x == "world" else "default" if x == "default" else ctx.q(x)
                           for x in g_.collides_with) for q, (g_, ctx) in reg.collision_groups.items()}
    excludes = [(reg.quiet_match(ctx, a, "node"), reg.quiet_match(ctx, b, "node"))
                for ctx in reg.ctxs for a, b in ((ctx.space.collision.exclude if ctx.space.collision else None) or [])]
    collision = []
    for g in range(G):
        excluded = {frozenset((grp.parents[r], grp.children[r])) for grp, r in edge_order[g].values()
                    if not grp.rec.collide}
        types = {nid: grp.type for nid, (grp, _) in node_order[g].items()}
        for a, b in excludes:
            for x, tx in types.items():
                if tx not in a:
                    continue
                for y, ty in types.items():
                    if x != y and ty in b:
                        excluded.add(frozenset((x, y)))
        collision.append(RCollision(groups, excluded))

    if rep.problems:
        return None, rep.problems
    materials = {q: R.material(q) for q in reg.materials}
    return ResolvedBatch((reg.root.space.name, reg.hash), plist, materials, node_groups, edge_groups, hyper_groups,
                         list(zip(node_order, edge_order, hyper_order)), collision, roots,
                         R.settings), []


def _resolve(doc: CDRF, name: Optional[str] = None, search: Iterable = (),
             check_space: bool = True, check_constraints: bool = True) -> tuple[Optional[Resolved], list]:
    if name is None:
        names = graph_names(doc)
        if len(names) != 1:
            raise ValueError(f"the document has {len(names)} graphs; name the one to resolve")
        name = names[0]
    b, problems = _resolve_many(doc, [name], search, check_space, check_constraints)
    return (None if b is None else b[0]), problems


def resolve(doc: CDRF, name: Optional[str] = None, search: Iterable = (), check_space: bool = True,
            *, check_constraints: bool = True) -> Resolved:
    """Validate one of `doc`'s graphs against its space and resolve it to numbers.

    - `doc`: a document with graphs (and their space, or `graph.space` refs that `search` or `path` finds).
    - `name`: the graph; `None` for the document's only graph.
    - `search`: directories to look in for spaces by name and hash (imports, and the graph's space).
    - `check_space`: also check the space on its own (SPEC §10.1, last paragraph). A caller resolving many graphs
      of one space it has already checked may skip it.
    - `check_constraints`: evaluate declared Space constraints (default True). False supports geometric
      queries of complete candidates that violate budgets; all physical/domain checks still apply.

    Raises `ValidationError` listing every problem.
    """
    r, problems = _resolve(doc, name, search, check_space, check_constraints)
    if problems:
        raise ValidationError(source_problems(doc, problems))
    return r


def resolve_many(doc: CDRF, names: Optional[Iterable[str]] = None, search: Iterable = (),
                 check_space: bool = True, *, check_constraints: bool = True) -> ResolvedBatch:
    """Validate and resolve many of `doc`'s graphs, all of one space, together. Formula execution
    uses isolated scalar Starlark scopes per row; resolved numeric results are stored as numpy arrays. `batch[i]` is graph `names[i]`.

    - `names`: the graphs, in batch order; `None` for all of them.
    - `search`, `check_space`: as `resolve`.

    Raises `ValidationError` listing every problem, each headed `graph '<name>':`.
    """
    b, problems = _resolve_many(doc, names, search, check_space, check_constraints)
    if problems:
        raise ValidationError(source_problems(doc, problems))
    return b


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
