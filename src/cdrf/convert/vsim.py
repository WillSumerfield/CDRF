"""The VSim converter (SPEC §11): one graph as one `.vsim` robot file, plus its sidecar.

VSim builds a tree of links joined by joints, every link's frame parallel to the base's, or with `frames="joint"`
at its parent port's frame. A link is a node with
the rigid-edge children merged into it when `merge_rigid` allows, except a child that has a body and carries a
sensor: a VSim contact reading is per link, so that child keeps its own. Mass is a density VSim integrates over the collision shapes
when every shape of a link shares one, else the resolved inertial written out. A node with no body on a joint, and
every stage between joints in series, is a small explicit mass: VSim has no massless links.

What VSim's file cannot hold is reported in the sidecar (`report`); with `strict`, it is refused instead.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional, Union

from .. import inertia as M
from ..files import ValidationError, Problem
from ..frames import I3, Tf, matmul, transpose, rpy_matrix
from ._common import (Out as _Out, contact_defaults, f as _f, followers, lost_collisions, mesh_path, mimic, stage,
                      tree, v as _v)
from ..model import CDRF, VERSION
from ..resolve import Resolved, RJoint, RNode, resolve

TARGET = "vsim"
UNLIMITED = 3.4e38

_X_TO_Z = rpy_matrix(0.0, -math.pi / 2, 0.0)  # VSim cylinders and capsules lie along x, CDRF's along z
_ROT0 = "0.0 0.0 0.0 1.0"
_MESH_SETTINGS = ('<settings planeNormalTolerance="0.95" inflation="0" minThickness="1e-4" maxVerts="64" '
                  'mapResolution="0"/>')


@dataclass
class VSimBody:
    """One converted graph.

    - `xml`: the `.vsim` robot file.
    - `name`: the articulation (`<robot name>`), the base node's id.
    - `fixed`: whether the base link is pinned to the world (the base is anchored); pass it to the importer.
    - `link_of`: node id → the link it is in.
    - `links`: link → its node ids, head first; a stage holds none.
    - `shapes`: link → `(node id, collision index)` per `<collision>`, in file order.
    - `sensors`: sensor name (`n.s`) → `(link, offset, xyzw rotation)`, the site's frame in the link frame.
    - `joints`: joint name → `(parent link, child link)`, a rigid edge's fixed joint included.
    - `drivers`: joint name → `(node id, drive name)` of the drive turning it, for every actuated joint.
    - `gears`: joint name → its motor's gear.
    - `frames`: link → its frame in the base node's frame, every joint at 0.
    - `pose`: node id → its frame in the base node's frame, every joint at 0 (the layout's, SPEC §11.2).
    - `sidecar`: SPEC §11.4.
    """
    xml: str
    name: str
    fixed: bool
    link_of: dict[str, str]
    links: dict[str, list[str]]
    shapes: dict[str, list[tuple[str, int]]]
    sensors: dict[str, tuple[str, tuple]]
    joints: dict[str, tuple[str, str]]
    drivers: dict[str, tuple[str, str]]
    gears: dict[str, float]
    frames: dict[str, Tf]
    pose: dict[str, Tf]
    sidecar: dict = field(default_factory=dict)


def _q(R) -> str:
    return _v(Tf(R).quat)


def convert(r: Union[Resolved, CDRF], strict: bool = False, frames: str = "base",
            names: Optional[Callable[[str, str], str]] = None,
            order: Optional[Callable[[str, str], Any]] = None) -> VSimBody:
    """Convert a resolved graph (or a document, resolved first) to VSim.

    - `r`: the graph.
    - `strict`: refuse anything VSim's file would drop or emulate, instead of reporting it.
    - `frames`: `"base"`, every link parallel to the base and joint axes turned into base axes; or `"joint"`, a
      link that hangs on an edge takes its parent port's frame, so a joint's axis is written as the space states
      it. The bodies are the same; link orientations (what VSim reports per link) differ.
    - `names`: `names(kind, name)` → the name to write, `kind` one of `"link"`, `"joint"`, `"sensor"` and `name`
      the graph's (SPEC §11.1); `None` keeps the graph's. Every name in the result is the written one.
    - `order`: `order(kind, name)` → a sort key, `kind` one of `"link"`, `"joint"`, `"motor"` (`name` its joint's),
      `"sensor"` and `"node"` (a link's members: their shapes are written in this order, every collision before
      any visual); `name` is the graph's. `None` keeps tree order.

    Raises `ValidationError` naming every refusal: a cycle, several components, an anchored node besides the base,
    a joint VSim has no type for, a jointed edge entered from its child.
    """
    if frames not in ("base", "joint"):
        raise ValueError(f"frames must be 'base' or 'joint', not {frames!r}")
    if isinstance(r, CDRF):
        r = resolve(r)
    out = _Out(strict)
    t = tree(r, "VSim", out, rotated=frames == "joint")
    led = followers(r, out)
    base = r.nodes[t.base]
    pose, link_of, links, tree_link = t.pose, t.link_of, t.links, t.tree_link
    frames = t.frames
    link_order = list(links)
    if names is None:
        def names(kind, x):
            return x
    if order is None:
        def order(kind, x):
            return 0
    L_, J_ = (lambda x: names("link", x)), (lambda x: names("joint", x))
    led = {k: (J_(leader), h) for k, (leader, h) in led.items()}

    link_xml, joint_xml, motor_xml, sensor_xml = {}, {}, {}, {}
    shapes: dict[str, list] = {}
    sensors: dict[str, tuple] = {}
    joints: dict[str, tuple] = {}
    drivers: dict[str, tuple] = {}
    gears: dict[str, float] = {}

    def motor(j: RJoint) -> None:
        if j.driver is not None:
            d = r.nodes[j.driver[0]].drives[j.driver[1]]
            x = _motor(j, J_(j.name), d, out)
            if x:
                motor_xml[j.name] = x
                drivers[J_(j.name)], gears[J_(j.name)] = j.driver, d.gear

    # the anchor: a world-pinned link and a stage after every joint but the last
    anchor = base.anchor
    fixed = anchor is not None
    if anchor is not None and anchor.joints:
        mass, inertia = _stage(base.features, f"nodes/{base.id}", out)
        pinned = f"{base.id}.anchor"
        link_xml[pinned] = _massless(L_(pinned), mass, inertia)
        frames[pinned] = anchor.frame.inverse()  # the world pin, seen from the base
        links[pinned] = []
        at = pinned
        for k, j in enumerate(anchor.joints):
            last = k == len(anchor.joints) - 1
            child = base.id if last else f"{j.name}.stage"
            if not last:
                link_xml[child] = _massless(L_(child), mass, inertia)
                frames[child], links[child] = anchor.frame.inverse(), []
            origin = anchor.frame if last else Tf()
            joint_xml[j.name] = _joint(j, J_(j.name), L_(at), L_(child), origin.p, origin.R, j.axis, base, led, out)
            joints[j.name] = (at, child)
            motor(j)
            at = child

    # links in tree order
    for ln in link_order:
        L = frames[ln]
        members = sorted(((m, L.inverse() * pose[m]) for m in links[ln]), key=lambda mt: order("node", mt[0]))
        shapes[ln] = []
        parts, densities, explicit, missing = [], set(), False, False
        geom, vis, margins = [], [], set()
        for m, T in members:
            b = r.nodes[m].body
            if b is None:
                continue
            if b.deformable is not None:
                out.note(f"nodes/{m}/body", "a deformable body is not in VSim's file", "dropped")
                continue
            for i, s in enumerate(b.collision):
                x = _shape("collision", s, T * s.frame, out, f"nodes/{m}/body/collision/{i}")
                if x is not None:
                    geom.append(x)
                    shapes[ln].append((m, i))
                    densities.add(s.density)
                    missing |= not s.density
                    contact_defaults(s.friction, s.restitution, s.contact, f"nodes/{m}/body/collision/{i}", "VSim",
                                     out)
                for k in ("friction", "restitution", "contact"):
                    if getattr(s, k) is not None:
                        out.note(f"nodes/{m}/body/collision/{i}", f"{k} is set through VSim's API, not its file",
                                 "dropped")
                for k in s.vsim:
                    out.note(f"nodes/{m}/body/collision/{i}", f"vsim.{k} is set through VSim's API, not its file",
                             "dropped")
                for k in s.mujoco:
                    out.note(f"nodes/{m}/body/collision/{i}", f"mujoco.{k}; VSim has no such setting", "dropped")
                if s.margin is not None:
                    margins.add(s.margin)
                if s.group != "default":
                    out.note(f"nodes/{m}/body/collision/{i}", f"collision group {s.group}", "dropped")
            if b.visual is not b.collision:
                for i, s in enumerate(b.visual):
                    x = _shape("visual", s, T * s.frame, out, f"nodes/{m}/body/visual/{i}")
                    if x is not None:
                        vis.append(x)
                    if s.color is not None or s.texture is not None:
                        out.note(f"nodes/{m}/body/visual/{i}", "colour and texture are set through VSim's API",
                                 "dropped")
            if b.mass is not None:
                parts.append(M.transformed(b.mass, T))
                explicit |= b.explicit
        if parts and not explicit and not missing and len(densities) == 1:
            inertial = _density_inertial(next(iter(densities)))
        elif parts:
            mp = M.combine(parts)
            inertial = _full_inertial(mp)
        else:
            mass, inertia = (_stage(r.edges[tree_link[ln][0]].features, f"edges/{tree_link[ln][0]}", out)
                             if ln in tree_link else _stage(r.nodes[ln].features, f"nodes/{ln}", out))
            inertial = _explicit_inertial(mass, inertia)
        geom += vis
        body = "\n" + "\n".join(geom) if geom else ""
        if margins:
            # VSim's contact offset is per link
            if len(margins) > 1:
                out.note(f"links/{ln}", f"shape margins {sorted(margins)}; the link takes the largest", "emulated")
            body += f'\n        <miscellaneous contactOffset="{_f(max(margins))}"/>'
        link_xml[ln] = f'    <link name="{L_(ln)}">{inertial}{body}\n    </link>'

        for m, T in members:
            for sid, site in r.nodes[m].sites.items():
                if site.sensor is None:
                    continue
                name = f"{m}.{sid}"
                if site.sensor["kind"] != "touch":
                    out.note(f"nodes/{m}/sites/{sid}", f"a {site.sensor['kind']} sensor", "dropped")
                    continue
                if site.sensor["noise"]:
                    out.note(f"nodes/{m}/sites/{sid}", "sensor noise", "dropped")
                F = T * site.frame
                off = F.p
                sensors[names("sensor", name)] = (L_(ln), off, F.quat)
                sensor_xml[name] = (f'        <sensor name="{names("sensor", name)}" link="{L_(ln)}" '
                                    f'offset="{_v(off)}" flags="contact "/>')

    # edge joints, stages between joints in series
    for ln, (eid, plink) in tree_link.items():
        e = r.edges[eid]
        rel_tf = frames[plink].inverse() * frames[ln]  # the link in its parent's frame
        rel, rel_R = rel_tf.p, rel_tf.R
        if not e.joints:
            name = eid  # a rigid edge kept as its own link hangs on a fixed joint named after the edge
            joint_xml[name] = _fixed(J_(name), L_(plink), L_(ln), rel, rel_R)
            joints[name] = (plink, ln)
            continue
        # axes: the port's (the link's own, laid out rotated), else turned into base axes
        R = I3 if t.rotated else (pose[e.parent] * r.nodes[e.parent].ports[e.parent_port]).R
        mass = inertia = None
        at = plink
        for k, j in enumerate(e.joints):
            last = k == len(e.joints) - 1
            child = ln if last else f"{j.name}.stage"
            if not last:
                if mass is None:
                    mass, inertia = _stage(e.features, f"edges/{eid}", out)
                link_xml[child] = _massless(L_(child), mass, inertia)
                frames[child], links[child] = Tf([row[:] for row in frames[ln].R], frames[ln].p), []
            axis = None if j.axis is None else tuple(sum(R[i][c] * j.axis[c] for c in range(3)) for i in range(3))
            joint_xml[j.name] = _joint(j, J_(j.name), L_(at), L_(child), rel if k == 0 else (0.0, 0.0, 0.0),
                                       rel_R if k == 0 else I3, axis, r.nodes[j.driver[0]] if j.driver else None,
                                       led, out)
            joints[j.name] = (at, child)
            motor(j)
            at = child

    # collision exclusions VSim does not already make (it skips a joint's two links)
    adjacent = {frozenset(v) for v in joints.values()}
    for pair in sorted(r.collision.excluded, key=sorted):
        a, b = (link_of.get(n) for n in sorted(pair))
        if a is None or b is None or a == b or frozenset((a, b)) in adjacent:
            continue
        out.note(f"collision/{a}-{b}", "a collision exclusion between non-adjacent links", "dropped")
    lost_collisions(r, t, lambda a, b: frozenset((a, b)) in adjacent, out)

    for j in (j for e in r.edges.values() for j in e.joints):
        for k in j.mujoco:
            out.note(f"joints/{j.name}", f"mujoco.{k}; VSim has no such setting", "dropped")
    for k, x in r.settings.items():
        if x:
            out.note(f"settings/mujoco/{k}", f"mujoco.{k}; VSim has no such setting", "dropped")
    if out.refusals:
        raise ValidationError(out.refusals)
    def ordered(kind, xs: dict) -> list:
        return [xs[k] for k in sorted(xs, key=lambda k: order(kind, k))]
    parts = [f'<robot name="{base.id}">', *ordered("link", link_xml), *ordered("joint", joint_xml), "    <actuator>",
             *ordered("motor", motor_xml), "    </actuator>"]
    if sensor_xml:
        parts += ["    <forceSensor>", *ordered("sensor", sensor_xml), "    </forceSensor>"]
    parts.append("</robot>")
    user = {k: v.user for group in (r.nodes, r.edges, r.hyperedges) for k, v in group.items() if v.user}
    sidecar = {"cdrf": VERSION, "target": TARGET, "space": {"name": r.space[0], "hash": r.space[1]},
               "applied": {}, "user_features": user, "report": out.report}
    return VSimBody("\n".join(parts), base.id, fixed, {n: L_(l) for n, l in link_of.items()},
                    {L_(k): v for k, v in links.items()}, {L_(k): v for k, v in shapes.items()}, sensors,
                    {J_(k): (L_(a), L_(b)) for k, (a, b) in joints.items()}, drivers, gears,
                    {L_(k): v for k, v in frames.items()}, t.pose, sidecar)


def save(body: VSimBody, path: Union[str, Path]) -> Path:
    """Write `body` to `path` and its sidecar to `<path>.json`. Returns `path`."""
    path = Path(path)
    path.write_text(body.xml + "\n")
    Path(f"{path}.json").write_text(json.dumps(body.sidecar, indent=1) + "\n")
    return path


def apply(sidecar: dict, env_def, articulation_def) -> None:
    """Set up, through VSim's API, what the sidecar's `applied` holds, on an imported articulation before it is
    finalized. Nothing is applied yet: friction materials, tendons and deformables come with a library that uses
    them. Raises `NotImplementedError` for any entry."""
    if sidecar.get("applied"):
        raise NotImplementedError(f"cdrf.vsim.apply: not yet {sorted(sidecar['applied'])}")


# --- elements ------------------------------------------------------------------------------------------------

def _stage(features: dict, where: str, out: _Out) -> tuple[float, float]:
    return stage(features, "vsim", where, out)


def _density_inertial(density: float) -> str:
    return f"""
        <inertial>
            <origin xyz="0.0 0.0 0.0" rot="{_ROT0}"/>
            <mass value="-1.0"/>
            <density value="{_f(density)}"/>
            <inertia ixx="-1.0" iyy="-1.0" izz="-1.0" ixy="-1.0" ixz="-1.0" iyz="-1.0"/>
        </inertial>"""


def _full_inertial(mp: M.MassProps) -> str:
    t = M.entries(mp.inertia)
    inertia = " ".join(f'{k}="{_f(t[k])}"' for k in ("ixx", "iyy", "izz", "ixy", "ixz", "iyz"))
    return f"""
        <inertial>
            <origin xyz="{_v(mp.com)}" rot="{_ROT0}"/>
            <mass value="{_f(mp.mass)}"/>
            <density value="-1"/>
            <inertia {inertia}/>
        </inertial>"""


def _explicit_inertial(mass: float, inertia: float) -> str:
    m, i = _f(mass), _f(inertia)
    return f"""
        <inertial>
            <origin xyz="0.0 0.0 0.0" rot="{_ROT0}"/>
            <mass value="{m}"/>
            <density value="-1"/>
            <inertia ixx="{i}" iyy="{i}" izz="{i}" ixy="0.0" ixz="0.0" iyz="0.0"/>
        </inertial>"""


def _massless(name: str, mass: float, inertia: float) -> str:
    return f'    <link name="{name}">{_explicit_inertial(mass, inertia)}\n    </link>'


def _shape(tag: str, s, T: Tf, out: _Out, where: str) -> Optional[str]:
    """One `<collision>`/`<visual>`, `T` the shape frame in the link frame."""
    R = T.R
    d = s.dims
    if s.kind == "box":
        g = f'<box size="{_v(c / 2 for c in d["size"])}"/>'
    elif s.kind == "sphere":
        g = f'<sphere radius="{_f(d["radius"])}"/>'
    elif s.kind in ("cylinder", "capsule"):
        R = matmul(R, _X_TO_Z)
        if s.kind == "cylinder" and tag == "collision":
            out.note(where, "a cylinder; VSim builds it as a capsule (its mass and contacts include the caps)",
                     "emulated")
        g = f'<{s.kind} length="{_f(d["length"] / 2)}" radius="{_f(d["radius"])}"/>'
    elif s.kind == "mesh":
        if d["convex"] != "hull":
            out.note(where, f"mesh convex {d['convex']!r}: VSim collides the hull", "emulated")
        path = mesh_path(s)
        g = f'<mesh filename="{path}" scale="{_v(d["scale"])}"/>\n                {_MESH_SETTINGS}'
    else:
        out.note(where, f"a {s.kind} shape", "dropped")
        return None
    queries = "true" if tag == "collision" else "false"
    return f"""        <{tag}>
            <origin xyz="{_v(T.p)}" rot="{_q(R)}"/>
            <geometry>
                {g}
                <queryProperties useQueries="{queries}"/>
            </geometry>
        </{tag}>"""


def _head(name: str, kind: str, parent: str, child: str, p, R) -> list[str]:
    o = f'xyz="{_v(p)}" rot="{_q(R)}"'
    return [f'    <joint name="{name}" type="{kind}">', f'        <child link="{child}"/>',
            f'        <parent link="{parent}"/>', f'        <origin {o}/>', f'        <linkTransform {o}/>']


def _fixed(name: str, parent: str, child: str, p, R) -> str:
    return "\n".join([*_head(name, "fixed", parent, child, p, R), "    </joint>"])


def _joint(j: RJoint, name: str, parent: str, child: str, p, R, axis, driver_node: Optional[RNode], led: dict,
           out: _Out) -> str:
    """One revolute or prismatic `<joint>` written as `name`; `axis` in the parent link's axes, `led` from
    `followers` with leaders as written."""
    where = f"joints/{j.name}"
    if j.type not in ("revolute", "continuous", "prismatic"):
        out.refuse(where, f"a {j.type} joint; VSim's converter does not write it yet")
        return ""
    lines = _head(name, "prismatic" if j.type == "prismatic" else "revolute", parent, child, p, R)
    lines.append(f'        <axis xyz="{_v(axis)}"/>')
    d = driver_node.drives[j.driver[1]] if j.driver else None
    if j.limit is not None:
        effort = d.effort if d is not None and d.effort is not None else UNLIMITED
        velocity = d.velocity if d is not None and d.velocity is not None else UNLIMITED
        if d is None or d.effort is None or d.velocity is None:
            out.note(where, f"a limited joint needs effort and velocity; unstated ones are {UNLIMITED}", "default")
        lines.append(f'        <limit lower="{_f(j.limit[0])}" upper="{_f(j.limit[1])}" effort="{_f(effort)}" '
                     f'velocity="{_f(velocity)}"/>')
    elif d is not None:
        for k in ("effort", "velocity"):
            if getattr(d, k) is not None:
                out.note(where, f"{k}; VSim holds it only on a joint with a limit", "dropped")
    dyn = j.dynamics
    if dyn.get("spring_ref"):
        out.note(where, "spring_ref", "dropped")
    if any(dyn.get(k) for k in ("damping", "stiffness", "friction", "armature")):
        lines.append(f'        <dynamics damping="{_f(dyn["damping"])}" stiffness="{_f(dyn["stiffness"])}" '
                     f'friction="{_f(dyn["friction"])}" armature="{_f(dyn["armature"])}"/>')
    if j.name in led:
        lines.append(f"        {mimic(led, j.name)}")
    lines.append("    </joint>")
    return "\n".join(lines)


def _motor(j: RJoint, name: str, d, out: _Out) -> str:
    where = f"joints/{j.name}"
    if d.control != "torque":
        out.note(where, f"a {d.control} drive; VSim's converter writes torque motors only", "dropped")
        return ""
    if d.time_constant:
        out.note(where, "drive time_constant", "dropped")
    lo, hi = d.action_range if d.action_range is not None else (-UNLIMITED, UNLIMITED)
    return f'        <motor name="{name}" joint="{name}" gear="{_f(d.gear)}" lowLimit="{_f(lo)}" highLimit="{_f(hi)}"/>'
