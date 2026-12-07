"""Resolve a graph to numbers (SPEC §6–§10), checking the rules of §10.1 on the way.

The result is graph-shaped and simulator-neutral: every expression evaluated, every default filled, drives merged
into the joints they turn, mass properties computed. `layout` lays it out as trees for converters that need one.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional, Union

from . import expr as X
from . import inertia as M
from .files import Problem, ValidationError, pointer
from .frames import I3, Mat, Tf, Vec, matmul, mat_vec, quat_matrix, rpy_matrix, transpose
from .model import (Body, CollisionShape, Document, Drive, Edge, EdgeType, Feature, Frame, Graph, HyperedgeType,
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


@dataclass
class RJoint:
    """A joint, drive fields merged in.

    - `name`: `e/k` for joint `k` of edge `e`, `n.anchor/k` for an anchor joint (SPEC §11.1).
    - `driver`: `(node id, drive name)` of the drive that turns it, or `None` (passive).
    - `axis` (revolute, continuous, prismatic) / `axes` (universal): unit vectors in the parent port frame (anchor
      joints: the world frame).
    - `limit`: `(lo, hi)`; a cone half-angle for spherical; `None` for continuous.
    - `dynamics`: all five fields, missing ones 0.
    - `initial`: the start position, or `None`.
    - `mujoco`: its MuJoCo-only settings (SPEC §7.3), the space's `settings.mujoco.joint` under its own.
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
    `merge_rigid`: the graph node's permission, else the root space default, else True (SPEC §11.2)."""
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


@dataclass
class REdge:
    """One edge. `zero`: the child's node frame in the parent's with every joint at 0 (`P_parent · M · P_child⁻¹`).
    `compliance`: `{"stiffness": 6, "damping": 6}` or `None`."""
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


@dataclass
class RHyperedge:
    """One hyperedge (SPEC §8).

    - `joints`: `[(edge id, joint index, coef)]`.
    - `route`: `[(step, node id, site id)]`, step `site` or `wrap`.
    - `crank`, `slider`: `(node id, site id)`.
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
    - `torso`: the node the graph names as its torso, or `None`.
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
    torso: Optional[str] = None
    settings: dict = field(default_factory=dict)

    def layout(self):
        """The tree layout of SPEC §11.2 (`layout.Layout`)."""
        from .layout import layout
        return layout(self)


# --- evaluation ----------------------------------------------------------------------------------------------

class Report:
    """Collects problems. `space_mode` keeps only syntax, name and type failures (math at defaults is fine)."""

    def __init__(self, space_mode: bool = False):
        self.problems: list[Problem] = []
        self.space_mode = space_mode

    def add(self, where: str, message: str, kind: str = "rule") -> None:
        if self.space_mode and kind == "math":
            return
        p = Problem(where, message)
        if p not in self.problems:
            self.problems.append(p)


class _Ev:
    """Evaluates fields of one element against `scope`; failures go to `rep` at `where` + the field's path."""

    def __init__(self, scope: dict, rep: Report, where: str, label: str = ""):
        self.scope, self.rep, self.where, self.label = scope, rep, where, label

    def fail(self, path, msg: str, kind: str = "rule"):
        self.rep.add(self.where + pointer(*path), f"{self.label}{msg}", kind)

    def raw(self, v, path):
        try:
            return X.value(v, self.scope)
        except X.ExprError as e:
            self.fail(path, str(e), e.kind)
            return _BAD

    def num(self, v, path, default=None, nonneg: bool = False):
        if v is None:
            return default
        if type(v) is float and not (nonneg and v < 0):  # the common case: a literal
            return v
        r = self.raw(v, path)
        if r is _BAD:
            return 0.0 if default is None else default
        if isinstance(r, bool) or not isinstance(r, (int, float)):
            self.fail(path, f"needs a number, got {r!r}", "type")
            return 0.0 if default is None else default
        if nonneg and r < 0:
            self.fail(path, f"must be >= 0, got {r}")
        return float(r)

    def restitution(self, v, path):
        r = self.num(v, path)
        if r is not None and not 0 <= r <= 1:
            self.fail(path, f"must lie in [0, 1], got {r}")
        return r

    def vec(self, v, n: int, path, default=None):
        if v is None:
            return default
        if all(type(c) is float for c in v):
            return tuple(v)
        return tuple(self.num(c, (*path, i)) for i, c in enumerate(v))

    def text(self, v, path):
        if v is None:
            return None
        r = self.raw(v, path)
        if r is _BAD:
            return ""
        if not isinstance(r, str):
            self.fail(path, f"needs a string, got {r!r}", "type")
            return ""
        return r

    def boolean(self, v, path, default=None):
        if v is None:
            return default
        r = self.raw(v, path)
        if r is _BAD:
            return bool(default)
        if not isinstance(r, bool):
            self.fail(path, f"needs a bool, got {r!r}", "type")
            return bool(default)
        return r

    def bare(self, text: str, path):
        """A bare boolean expression (`where`, constraints)."""
        try:
            r = X.evaluate(X.parse(text), self.scope, text)
        except X.ExprError as e:
            self.fail(path, str(e), e.kind)
            return None
        if not isinstance(r, bool):
            self.fail(path, f"{text!r} needs to be a bool, got {r!r}", "type")
            return None
        return r

    def unit(self, v, path, default=None):
        a = self.vec(v, 3, path, default)
        if a is None:
            return None
        n = math.sqrt(sum(c * c for c in a))
        if n == 0.0:
            self.fail(path, "axis is zero")
            return (1.0, 0.0, 0.0)
        return tuple(c / n for c in a)

    def frame(self, f: Optional[Frame], path) -> Tf:
        if f is None:
            return Tf()
        p = self.vec(f.xyz, 3, (*path, "xyz"), (0.0, 0.0, 0.0))
        if f.rpy is not None:
            return Tf(rpy_matrix(*self.vec(f.rpy, 3, (*path, "rpy"))), p)
        if f.quat is not None:
            q = self.vec(f.quat, 4, (*path, "quat"))
            if abs(math.sqrt(sum(c * c for c in q)) - 1.0) > 1e-6:
                self.fail((*path, "quat"), "quaternion must have unit norm")
                return Tf(p=p)
            return Tf(quat_matrix(*q), p)
        return Tf(p=p)

    def limit(self, v, path, spherical: bool):
        if v is None:
            return None
        if spherical:
            return self.num(v, path)
        if not isinstance(v, list):
            self.fail(path, "needs [lo, hi]", "type")
            return None
        lo, hi = self.vec(v, 2, path)
        if lo > hi:
            self.fail(path, f"lo {lo} > hi {hi}")
        return lo, hi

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


def domain_problem(f: Feature, v) -> Optional[str]:
    """Why `v` is outside feature `f`'s domain, or `None`."""
    t = f.type
    if t == "real" and (isinstance(v, bool) or not isinstance(v, (int, float))):
        return f"{v!r} is not a real"
    if t == "integer" and (isinstance(v, bool) or not isinstance(v, int)) and not (
            isinstance(v, float) and v.is_integer()):
        return f"{v!r} is not an integer"
    if t in ("real", "integer"):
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
                   where: str) -> dict:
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
                rep.add(w, f"no feature {name!r}")
            elif f.fixed:
                rep.add(w, f"{name!r} is fixed")
            elif f.shared:
                rep.add(w, f"{name!r} is shared: set it in graph.shared")
            elif (msg := domain_problem(f, v)) is not None:
                rep.add(w, msg)
    return out


def params_scope(ctx: Ctx, params: dict) -> dict:
    """Parameter values as `ctx` reads them (`name`, `alias:name`)."""
    return {l: v for q, v in params.items() if (l := ctx.local(q)) is not None}


class Resolver:
    """Evaluates the elements of one registry. Used for graphs and, at defaults, for the space check."""

    def __init__(self, reg: Registry, params: dict, rep: Report):
        self.reg, self.params, self.rep = reg, params, rep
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

    def material(self, qual: str) -> dict:
        if qual not in self._materials:
            mat, ctx = self.reg.materials[qual]
            ev = _Ev(params_scope(ctx, self.params), self.rep, self.where(ctx, "materials", ctx.local(qual)))
            self._materials[qual] = {
                "density": ev.num(mat.density, ("density",), nonneg=True),
                "friction": ev.obj(mat.friction, ("friction",), nonneg=("static", "dynamic", "torsional", "rolling")),
                "restitution": ev.restitution(mat.restitution, ("restitution",)),
                "contact": ev.obj(mat.contact, ("contact",), nonneg=("stiffness", "damping")),
                "margin": ev.num(mat.margin, ("margin",), nonneg=True),
                "mujoco": ev.obj(mat.mujoco, ("mujoco",)) or {},
                "vsim": ev.obj(mat.vsim, ("vsim",), nonneg=("roughness",)) or {},
                "elastic": ev.obj(mat.elastic, ("elastic",), nonneg=("youngs_modulus", "damping"))}
            el = self._materials[qual]["elastic"]
            if el is not None and not -1 < el.get("poisson_ratio", 0) < 0.5:
                ev.fail(("elastic", "poisson_ratio"), "must lie in (-1, 0.5)")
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
                             if v is not None})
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

    def joint(self, ev: _Ev, j: Joint, path, name: str, drive: Optional[RDrive], driver, axis_map: Optional[Mat],
              initial) -> RJoint:
        t = j.type
        if j.axis is not None:
            axis = ev.unit(j.axis, (*path, "axis"))
        elif drive is not None and drive.axis is not None and axis_map is not None:
            axis = mat_vec(axis_map, drive.axis)
        else:
            axis = None
        if t in ("revolute", "continuous", "prismatic") and axis is None:
            ev.fail(path, f"{t} joint {name} has no axis (its own or its drive's)")
            axis = (1.0, 0.0, 0.0)
        axes = None if j.axes is None else [ev.unit(a, (*path, "axes", i)) for i, a in enumerate(j.axes)]
        lim = ev.limit(j.limit, (*path, "limit"), t == "spherical")
        if lim is None and drive is not None and t != "continuous":
            lim = drive.limit
        if lim is None and t == "revolute":
            ev.fail(path, f"{t} joint {name} has no limit (its own or its drive's)")
        if t == "continuous":
            lim = None
        own = {k: ev.num(v, (*path, "dynamics", k)) for k, v in _present(j.dynamics).items() if v is not None}
        dyn = {k: own.get(k, (drive.dynamics if drive else {}).get(k, 0.0)) for k in _DYN}
        init = initial if initial is not None else (
            None if j.initial is None else ev.vec(j.initial, 0, (*path, "initial")) if isinstance(j.initial, list)
            else ev.num(j.initial, (*path, "initial")))
        mj = {**self.joint_mujoco, **(ev.obj(j.mujoco, (*path, "mujoco")) or {})}
        return RJoint(name, t, driver, axis, axes, lim, dyn, init, mj)

    def driver(self, ev: _Ev, spec: str, path, roles: dict[str, RNode]) -> tuple[Optional[RDrive], Optional[tuple]]:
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
        return d, (node.id, name)

    # --- nodes ------------------------------------------------------------------------------------------------

    def shape(self, ev: _Ev, ctx: Ctx, s: Union[CollisionShape, VisualShape], path, scale: Vec,
              collision: bool) -> RShape:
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
            if p and p not in (ctx.space.assets or {}):
                ev.fail((*gp, "path"), f"mesh {p!r} is not listed in assets")
            # the body scale acts in node axes; in the mesh's own axes it is Rᵀ D R, which must stay diagonal
            D = [[scale[r] if r == c else 0.0 for c in range(3)] for r in range(3)]
            local = matmul(matmul(transpose(frame.R), D), frame.R)
            if any(abs(local[r][c]) > 1e-9 for r in range(3) for c in range(3) if r != c):
                ev.fail((*path, "frame"), "a non-uniform body scale on a rotated mesh shears it")
            dims = {"path": p, "convex": g.convex or "hull", "scale": tuple(local[i][i] for i in range(3)),
                    "unscaled": frame}
            frame = Tf(frame.R, tuple(s_ * c for s_, c in zip(scale, frame.p)))
        r = RShape(kind, dims, frame, base=ctx.base)
        if collision:
            mat = None
            if s.material is not None:
                q = ctx.q(s.material)
                if q not in self.reg.materials:
                    ev.fail((*path, "material"), f"unknown material {s.material!r}")
                else:
                    mat, r.material = self.material(q), q
            elif self.default_material is not None:
                mat, r.material = self.material(self.default_material), self.default_material
            r.density = ev.num(s.density, (*path, "density"), nonneg=True) if s.density is not None else (
                mat or {}).get("density")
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

    def body(self, ev: _Ev, ctx: Ctx, b: Body, path) -> RBody:
        if b.deformable is not None:
            d, dp = b.deformable, (*path, "deformable")
            q = ctx.q(d.material)
            mat = self.material(q) if q in self.reg.materials else None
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
            if d.kind == "cable" and rd.density:  # a cylinder along +x from the origin
                mp = M.primitive("cylinder", {"radius": rd.radius, "length": rd.length}, rd.density)
                mass = M.transformed(mp, Tf(rpy_matrix(0.0, math.pi / 2, 0.0), (rd.length / 2, 0.0, 0.0)))
            vis = [self.shape(ev, ctx, s, (*path, "visual", i), (1.0, 1.0, 1.0), False)
                   for i, s in enumerate(b.visual or [])]
            return RBody([], vis, mass, False, deformable=rd)
        scale = ev.vec(b.scale, 3, (*path, "scale"), (1.0, 1.0, 1.0))
        col = [self.shape(ev, ctx, s, (*path, "collision", i), scale, True) for i, s in enumerate(b.collision or [])]
        vis = [self.shape(ev, ctx, s, (*path, "visual", i), scale, False) for i, s in enumerate(b.visual or [])] \
            if b.visual is not None else col
        if b.inertial is not None:
            i, ip = b.inertial, (*path, "inertial")
            t = i.inertia
            tens = M.tensor(*(ev.num(getattr(t, k), (*ip, "inertia", k), 0.0) for k in
                              ("ixx", "iyy", "izz", "ixy", "ixz", "iyz"))) if t else M.tensor(0, 0, 0)
            mp = M.MassProps(ev.num(i.mass, (*ip, "mass"), nonneg=True), ev.vec(i.com, 3, (*ip, "com"),
                                                                                  (0.0, 0.0, 0.0)), tens)
            return RBody(col, vis, M.scale_inertial(b.scaling or "none", mp, scale), True, scale)
        parts = []
        for k, s in enumerate(col):
            if not s.density:
                continue
            try:
                if s.kind == "mesh":
                    if s.base is None:
                        ev.fail((*path, "collision", k), "mesh mass needs the file's directory (read it from a path)")
                        continue
                    parts.append(M.mesh(s.base / s.dims["path"], s.dims["convex"], s.dims["unscaled"], scale,
                                        s.density))
                else:
                    parts.append(M.transformed(M.primitive(s.kind, s.dims, s.density), s.frame))
            except (ValueError, OSError) as e:
                ev.fail((*path, "collision", k), str(e))
        mass = M.combine(parts) if parts and sum(p.mass for p in parts) > 0 else None
        if col and mass is None:
            ev.fail(path, "collision shapes but no mass: give a density, a material with one, or an inertial")
        return RBody(col, vis, mass, False, scale)

    def node(self, nid: str, qual: str, feats: dict, label: str = "") -> RNode:
        nt, ctx = self.reg.node_types[qual]
        local = ctx.local(qual)
        ev = _Ev({**params_scope(ctx, self.params), **feats}, self.rep, self.where(ctx, "node_types", local), label)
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
        drives = {n: self.drive(ev, d, ("drives", n), n) for n, d in (nt.drives or {}).items()}
        for n, d in drives.items():
            if isinstance(d.transmission, dict) and d.transmission["site"] not in sites:
                ev.fail(("drives", n, "transmission", "site"), f"no site {d.transmission['site']!r}")
        body = None if nt.body is None else self.body(ev, ctx, nt.body, ("body",))
        user = self.reg.user_features("node", qual, nt.features)
        node = RNode(nid, qual, feats, {k: feats[k] for k in user}, ports, sites, drives, body, None)
        af = (nt.features or {}).get("anchor")
        if af is not None and af.type != "anchor":
            ev.fail(("features", "anchor"), "the feature `anchor` must have type anchor")
        elif af is not None:
            opt = feats.get("anchor")
            a = (af.values or {}).get(opt)
            if a is not None:
                node.anchor = self.anchor(ev, node, opt, a, ("features", "anchor", "values", opt))
        return node

    def anchor(self, ev: _Ev, node: RNode, opt: str, a, path) -> RAnchor:
        F = ev.frame(a.frame, (*path, "frame"))
        joints = []
        for k, j in enumerate(a.joints):
            jp = (*path, "joints", k)
            if j.driver.split(".")[0] not in ("self", "none"):
                ev.fail((*jp, "driver"), f"an anchor joint's driver is self, self.<drive> or none, not {j.driver!r}")
                d, who = None, None
            else:
                d, who = self.driver(ev, j.driver, jp, {"self": node})
            joints.append(self.joint(ev, j, jp, f"{node.id}.anchor/{k}", d, who, F.R, None))
        return RAnchor(opt, F, joints)

    # --- edges and hyperedges ---------------------------------------------------------------------------------

    def edge(self, eid: str, e: Edge, pnode: RNode, cnode: RNode, feats: dict, label: str = "") -> REdge:
        et, ctx = self.reg.edge_types[e.type]
        scope = {**params_scope(ctx, self.params), **feats,
                 **{f"parent.{k}": v for k, v in pnode.features.items()},
                 **{f"child.{k}": v for k, v in cnode.features.items()}}
        ev = _Ev(scope, self.rep, self.where(ctx, "edge_types", ctx.local(e.type)), label)
        pp, cp = e.ports
        Pp, Pc = pnode.ports.get(pp, Tf()), cnode.ports.get(cp, Tf())
        mate = ev.frame(et.mate, ("mate",))
        to_joint = {"child": matmul(mate.R, transpose(Pc.R)), "parent": transpose(Pp.R)}
        init = e.initial or []
        if e.initial is not None and len(e.initial) != len(et.joints or []):
            self.rep.add(f"/graph/edges/{eid}/initial", f"{len(e.initial)} entries; the edge type has "
                                                        f"{len(et.joints or [])} joints")
        joints = []
        for k, j in enumerate(et.joints or []):
            jp = ("joints", k)
            d, who = self.driver(ev, j.driver, jp, {"parent": pnode, "child": cnode})
            role = j.driver.split(".")[0]
            joints.append(self.joint(ev, j, jp, f"{eid}/{k}", d, who, to_joint.get(role),
                                     init[k] if k < len(init) else None))
        comp = None
        if et.compliance is not None:
            comp = {"stiffness": ev.vec(et.compliance.stiffness, 6, ("compliance", "stiffness")),
                    "damping": ev.vec(et.compliance.damping, 6, ("compliance", "damping"), (0.0,) * 6)}
        user = self.reg.user_features("edge", e.type, et.features)
        return REdge(eid, e.type, e.parent, pp, e.child, cp, mate, joints, Pp * mate * Pc.inverse(), comp,
                     bool(et.collide), feats, {k: feats[k] for k in user})

    def hyperedge(self, hid: str, qual: str, members: dict[str, str], feats: dict, nodes: dict[str, RNode],
                  edges: dict[str, REdge], label: str = "") -> RHyperedge:
        ht, ctx = self.reg.hyperedge_types[qual]
        scope = {**params_scope(ctx, self.params), **feats}
        for role, mid in members.items():
            el = nodes.get(mid) if ht.members[role].node is not None else edges.get(mid)
            if el is not None:
                scope.update({f"{role}.{k}": v for k, v in el.features.items()})
        ev = _Ev(scope, self.rep, self.where(ctx, "hyperedge_types", ctx.local(qual)), label)
        user = self.reg.user_features("hyperedge", qual, ht.features)
        h = RHyperedge(hid, qual, ht.kind, dict(members), feats, {k: feats[k] for k in user})

        def site(ref: str, path):
            role, _, sid = ref.partition(".")
            if role not in ht.members or ht.members[role].node is None:
                ev.fail(path, f"{ref!r}: {role!r} is not a node role")
                return None
            n = nodes.get(members.get(role))
            if n is not None and sid not in n.sites:
                ev.fail(path, f"{ref!r}: node type {n.type} has no site {sid!r}")
            return members.get(role), sid

        for k, j in enumerate(ht.joints or []):
            jp = ("joints", k)
            m = ht.members.get(j.member)
            if m is None or m.edge is None:
                ev.fail((*jp, "member"), f"{j.member!r} is not an edge role")
                continue
            idx = j.index or 0
            e = edges.get(members.get(j.member))
            if e is not None and idx >= len(e.joints):
                ev.fail((*jp, "index"), f"edge {e.id} has {len(e.joints)} joints, no index {idx}")
            h.joints.append((members.get(j.member), idx, ev.num(j.coef, (*jp, "coef"))))
        for k, step in enumerate(ht.route or []):
            ref = step.site or step.wrap
            got = site(ref, ("route", k))
            if got is not None and step.wrap is not None:
                n = nodes.get(got[0])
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
            if h.ratio == 0:
                ev.fail(("ratio",), "must not be 0", "math")
        if ht.kind == "slider_crank":
            h.rod_length = ev.num(ht.rod_length, ("rod_length",), 1.0, nonneg=True)
            if h.rod_length == 0:
                ev.fail(("rod_length",), "must not be 0", "math")
        h.offset = ev.num(ht.offset, ("offset",), 0.0)
        for k in ("rest_length", "stiffness", "damping"):
            setattr(h, k, ev.num(getattr(ht, k), (k,), nonneg=True))
        if ht.kind == "spatial_tendon" and h.stiffness and h.rest_length is None:
            ev.fail(("stiffness",), "a spatial tendon with stiffness needs a rest_length", "math")
        h.limit = ev.limit(ht.limit, ("limit",), False)
        h.drive = None if ht.drive is None else self.drive(ev, ht.drive, ("drive",), "main")
        return h


# --- graphs --------------------------------------------------------------------------------------------------

def _check_couplings(hyper: dict[str, RHyperedge], rep: Report) -> None:
    """Report couplings that can't hold together (SPEC §10.1): a joint coupled to itself, one that follows two
    joints, and loops."""
    leaders: dict[tuple, list] = {}  # follower → [(coupling id, leader)], joints as (edge id, index)
    for hid, h in hyper.items():
        if h.kind != "coupling" or len(h.joints) != 2 or any(e is None for e, _, _ in h.joints):
            continue
        a, b = ((e, k) for e, k, _ in h.joints)
        where, name = pointer("graph", "hyperedges", hid), f"{b[0]}/{b[1]}"
        if a == b:
            rep.add(where, f"coupling {hid!r} couples joint {name} to itself")
            continue
        if b in leaders:
            rep.add(where, f"couplings {leaders[b][0][0]!r} and {hid!r} both lead joint {name}")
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
        rep.add(pointer("graph", "hyperedges", ids[0]), f"couplings {', '.join(map(repr, ids))} form a loop")


def _port_matches(pattern: Optional[str], port: str, default: str) -> bool:
    import re
    p = pattern or default
    return bool(re.fullmatch(p[3:], port)) if p.startswith("re:") else p == port


def _graph_space(doc: Document, search) -> tuple[Optional[Document], list[Problem]]:
    g = doc.graph
    if doc.space is not None:
        from .hashing import space_hash
        probs = []
        if g.space.name != doc.space.name:
            probs.append(Problem("/graph/space/name", f"names {g.space.name!r}; the file's space is "
                                                      f"{doc.space.name!r}"))
        h = space_hash(doc.space)
        if g.space.hash != h:
            probs.append(Problem("/graph/space/hash", f"the file's space hashes to {h}"))
        return doc, probs
    found = find_space(g.space, doc.base, search)
    if found is None or found.space is None:
        return None, [Problem("/graph/space", f"space {g.space.name!r} {g.space.hash} not found")]
    from .hashing import space_hash
    h = space_hash(found.space)
    if h != g.space.hash:
        return None, [Problem("/graph/space/hash", f"the space found hashes to {h}")]
    return found, []


def _resolve(doc: Document, search: Iterable = (), check_space: bool = True) -> tuple[Optional[Resolved], list]:
    from .validate import space_problems
    if doc.graph is None:
        raise ValueError("the document has no graph to resolve")
    sdoc, probs = _graph_space(doc, search)
    if sdoc is None:
        return None, probs
    reg = load(sdoc.space, sdoc.base, search)
    if check_space:
        sp = space_problems(reg)
        if sp:
            return None, probs + sp
    g: Graph = doc.graph
    rep = Report()
    rep.problems.extend(probs)

    # parameters
    params = {}
    for q, (f, ctx) in reg.parameters.items():
        params[q] = f.value if f.fixed else (g.parameters or {}).get(q, f.default)
    for q, v in (g.parameters or {}).items():
        w = pointer("graph", "parameters", q)
        if q in reg.groups or q in reg.trees:
            rep.add(w, f"{q!r} is a {'group' if q in reg.groups else 'tree'}, not a value")
        elif q not in reg.parameters:
            rep.add(w, f"no parameter {q!r}")
        elif reg.parameters[q][0].fixed:
            rep.add(w, f"{q!r} is fixed")
        elif (m := domain_problem(reg.parameters[q][0], v)) is not None:
            rep.add(w, m)

    # shared values
    for q, vals in (g.shared or {}).items():
        w = pointer("graph", "shared", q)
        decl = (reg.node_types.get(q) or reg.edge_types.get(q) or reg.hyperedge_types.get(q) or (None,))[0]
        if decl is None:
            rep.add(w, f"no type {q!r}")
            continue
        for name, v in vals.items():
            f = (decl.features or {}).get(name)
            if f is None or not f.shared:
                rep.add(w + pointer(name), f"{name!r} is not a shared feature of {q}")
            elif (m := domain_problem(f, v)) is not None:
                rep.add(w + pointer(name), m)
    shared = g.shared or {}

    R = Resolver(reg, params, rep)
    nodes: dict[str, RNode] = {}
    for nid, n in (g.nodes or {}).items():
        w = pointer("graph", "nodes", nid)
        if n.type not in reg.node_types:
            rep.add(w + "/type", f"no node type {n.type!r}")
            continue
        nt = reg.node_types[n.type][0]
        feats = feature_values(nt.features, n.features, shared.get(n.type), rep, w + "/features")
        nodes[nid] = R.node(nid, n.type, feats, f"node {nid!r}: ")
        nodes[nid].merge_rigid = n.merge_rigid if n.merge_rigid is not None else R.merge_rigid_default

    if g.torso is not None:
        w = pointer("graph", "torso")
        if g.torso not in (g.nodes or {}):
            rep.add(w, f"no node {g.torso!r}")
        elif g.torso in nodes and not reg.node_types[nodes[g.torso].type][0].torso:
            rep.add(w, f"node {g.torso!r} ({nodes[g.torso].type}) is not of a torso type")

    edges: dict[str, REdge] = {}
    used: dict[tuple[str, str], str] = {}
    for eid, e in (g.edges or {}).items():
        w = pointer("graph", "edges", eid)
        ok = True
        if e.type not in reg.edge_types:
            rep.add(w + "/type", f"no edge type {e.type!r}")
            ok = False
        for end, port in (("parent", e.ports[0]), ("child", e.ports[1])):
            nid = getattr(e, end)
            if nid not in (g.nodes or {}):
                rep.add(w + f"/{end}", f"no node {nid!r}")
                ok = False
            elif nid in nodes and port not in nodes[nid].ports:
                rep.add(w + f"/{end}_port", f"node {nid!r} ({nodes[nid].type}) has no port {port!r}")
                ok = False
            else:
                if (nid, port) in used:
                    rep.add(w, f"port {nid}.{port} already carries edge {used[(nid, port)]!r}")
                used[(nid, port)] = eid
        if not ok or e.parent not in nodes or e.child not in nodes:
            continue
        et, ctx = reg.edge_types[e.type]
        pn, cn = nodes[e.parent], nodes[e.child]
        if pn.type not in reg.quiet_match(ctx, et.parent, "node"):
            rep.add(w + "/parent", f"edge type {e.type} doesn't take parent type {pn.type}")
            ok = False
        if cn.type not in reg.quiet_match(ctx, et.child, "node"):
            rep.add(w + "/child", f"edge type {e.type} doesn't take child type {cn.type}")
            ok = False
        if not _port_matches(et.parent_port, e.ports[0], "out"):
            rep.add(w + "/parent_port", f"edge type {e.type} doesn't take parent port {e.ports[0]!r}")
            ok = False
        if not _port_matches(et.child_port, e.ports[1], "in"):
            rep.add(w + "/child_port", f"edge type {e.type} doesn't take child port {e.ports[1]!r}")
            ok = False
        feats = feature_values(et.features, e.features, shared.get(e.type), rep, w + "/features")
        if not ok:
            continue
        if et.where is not None:
            scope = {**params_scope(ctx, params), **feats, **{f"parent.{k}": v for k, v in pn.features.items()},
                     **{f"child.{k}": v for k, v in cn.features.items()}}
            if _Ev(scope, rep, R.where(ctx, "edge_types", ctx.local(e.type)), f"edge {eid!r}: ").bare(
                    et.where, ("where",)) is False:
                rep.add(w, f"edge type {e.type}'s `where` ({et.where}) is false here")
                continue
        edges[eid] = R.edge(eid, e, pn, cn, feats, f"edge {eid!r}: ")

    hyper: dict[str, RHyperedge] = {}
    for hid, h in (g.hyperedges or {}).items():
        w = pointer("graph", "hyperedges", hid)
        if h.type not in reg.hyperedge_types:
            rep.add(w + "/type", f"no hyperedge type {h.type!r}")
            continue
        ht, ctx = reg.hyperedge_types[h.type]
        ok = True
        if set(h.members) != set(ht.members):
            rep.add(w + "/members", f"roles {sorted(h.members)}; type {h.type} has {sorted(ht.members)}")
            ok = False
        for role, mid in h.members.items():
            m = ht.members.get(role)
            if m is None:
                continue
            if m.node is not None:
                n = nodes.get(mid)
                if mid not in (g.nodes or {}):
                    rep.add(w + f"/members/{role}", f"no node {mid!r}")
                    ok = False
                elif n is not None and n.type not in reg.quiet_match(ctx, m.node, "node"):
                    rep.add(w + f"/members/{role}", f"role {role} doesn't take node type {n.type}")
                    ok = False
            else:
                e = edges.get(mid)
                if mid not in (g.edges or {}):
                    rep.add(w + f"/members/{role}", f"no edge {mid!r}")
                    ok = False
                elif e is not None and e.type not in reg.quiet_match(ctx, m.edge, "edge"):
                    rep.add(w + f"/members/{role}", f"role {role} doesn't take edge type {e.type}")
                    ok = False
        feats = feature_values(ht.features, h.features, shared.get(h.type), rep, w + "/features")
        if ok:
            hyper[hid] = R.hyperedge(hid, h.type, h.members, feats, nodes, edges, f"hyperedge {hid!r}: ")
    _check_couplings(hyper, rep)

    # constraints
    for ctx in reg.ctxs:
        for i, c in enumerate(ctx.space.constraints or []):
            cw = ctx.where + pointer("constraints", i)
            if c.node_type is None:
                if _Ev(params_scope(ctx, params), rep, cw).bare(c.expr, ("expr",)) is False:
                    rep.add(cw, f"constraint {c.expr!r} is false")
                continue
            q = ctx.q(c.node_type)
            for nid, n in nodes.items():
                if n.type == q and _Ev({**params_scope(ctx, params), **n.features}, rep, cw,
                                       f"node {nid!r}: ").bare(c.expr, ("expr",)) is False:
                    rep.add(pointer("graph", "nodes", nid), f"constraint {c.expr!r} is false")

    # collision
    groups = {q: frozenset("world" if x == "world" else "default" if x == "default" else ctx.q(x)
                           for x in g_.collides_with) for q, (g_, ctx) in reg.collision_groups.items()}
    excluded = {frozenset((e.parent, e.child)) for e in edges.values() if not e.collide}
    for ctx in reg.ctxs:
        for pair in (ctx.space.collision.exclude if ctx.space.collision else None) or []:
            a, b = (reg.quiet_match(ctx, p, "node") for p in pair)
            for x in nodes.values():
                for y in nodes.values():
                    if x.id != y.id and x.type in a and y.type in b:
                        excluded.add(frozenset((x.id, y.id)))

    if rep.problems:
        return None, rep.problems
    materials = {q: R.material(q) for q in reg.materials}
    return Resolved((reg.root.space.name, reg.hash), params, materials, nodes, edges, hyper,
                    RCollision(groups, excluded), g.torso, R.settings), []


def resolve(doc: Document, search: Iterable = (), check_space: bool = True) -> Resolved:
    """Validate `doc`'s graph against its space and resolve it to numbers.

    - `doc`: a document with a graph (and its space, or a `graph.space` that `search` or its `path` finds).
    - `search`: directories to look in for spaces by name and hash (imports, and the graph's space).
    - `check_space`: also check the space on its own (SPEC §10.1, last paragraph). A caller resolving many graphs
      of one space it has already checked may skip it.

    Raises `ValidationError` listing every problem.
    """
    r, problems = _resolve(doc, search, check_space)
    if problems:
        raise ValidationError(problems)
    return r


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
