"""The URDF converter (SPEC §11.7): one graph as one URDF file, plus its sidecar.

The links are the tree converters' (`_common`), each frame parallel to the base node's, with a stage link
(`j.stage`) between joints in series. Plain URDF holds kinematics, inertials, limits, damping, dry friction and
couplings (`<mimic>`); on top of it the file carries what other loaders read:

- ROS `<transmission>`: each motor's gear (`mechanicalReduction`).
- `<gazebo>`: joint spring stiffness and rest position, contact friction and softness, self-collision (all pairs
  collide, SPEC §9) and touch sensors as contact sensors.
- `<mujoco><compiler>`: keep visuals, keep fixed links, keep mesh paths.

What none of them holds (armature, action ranges, exclusions, collision groups, ...) is reported. A floating base
is the root link with no world link, so the loader's fixed/floating flag decides; an anchored one hangs on a
`world` link. Capsules, which URDF lacks, are a cylinder and two spheres. Meshes are referenced by their path
relative to the document's base; `save` copies them beside the file.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

from .. import inertia as M
from ..frames import I3, Tf
from ..model import Document, VERSION
from ..resolve import Resolved, RJoint, RShape, resolve
from ._common import (Out, axis_in_base, contact_defaults, f, followers, lost_collisions, mesh_path, mimic,
                      sidecar, stage, tree, v)
from .mjcf import _copy_assets

TARGET = "urdf"
UNLIMITED = 3.4e38
WORLD = "world"


@dataclass
class URDFBody:
    """One converted graph.

    - `xml`: the URDF file.
    - `name`: the robot, the base node's id.
    - `fixed`: whether the base hangs on the `world` link (anchored).
    - `link_of`: node id → the link it is in.
    - `links`: link → its node ids, head first; a stage holds none.
    - `joints`: joint name → `(parent link, child link)`, fixed joints included.
    - `drivers`: joint name → `(node id, drive name)` of the drive turning it.
    - `gears`: joint name → its motor's gear.
    - `sensors`: sensor name → its link.
    - `assets`: path in the file → the mesh file it is copied from on `save`.
    - `sidecar`: SPEC §11.4.
    """
    xml: str
    name: str
    fixed: bool
    link_of: dict[str, str]
    links: dict[str, list[str]]
    joints: dict[str, tuple[str, str]]
    drivers: dict[str, tuple[str, str]]
    gears: dict[str, float]
    sensors: dict[str, str]
    assets: dict[str, Path]
    sidecar: dict = field(default_factory=dict)


def _origin(T: Tf) -> str:
    return f'<origin xyz="{v(T.p)}" rpy="{v(T.rpy)}"/>'


def convert(r: Union[Resolved, Document], strict: bool = False) -> URDFBody:
    """Convert a resolved graph (or a document, resolved first) to URDF.

    - `r`: the graph.
    - `strict`: refuse anything the file would drop or emulate, instead of reporting it.

    Raises `ValidationError` naming every refusal: a cycle, several components, an anchored node besides the base,
    a jointed edge entered from its child, a joint type URDF has no element for.
    """
    if isinstance(r, Document):
        r = resolve(r)
    out = Out(strict)
    t = tree(r, "URDF", out)
    led = followers(r, out)
    base = r.nodes[t.base]
    assets: dict[str, Path] = {}
    link_xml, joint_xml, trans_xml, gazebo_xml = [], [], [], []
    links = {k: list(x) for k, x in t.links.items()}
    joints, drivers, gears, sensors = {}, {}, {}, {}

    def inertial(mass, com, inertia) -> str:
        e = M.entries(inertia)
        i = " ".join(f'{k}="{f(e[k])}"' for k in ("ixx", "ixy", "ixz", "iyy", "iyz", "izz"))
        return (f'    <inertial>\n      <origin xyz="{v(com)}" rpy="0.0 0.0 0.0"/>\n      <mass value="{f(mass)}"/>'
                f'\n      <inertia {i}/>\n    </inertial>')

    def stage_link(name: str, feats: dict, where: str) -> None:
        mass, i = stage(feats, TARGET, where, out)
        link_xml.append(f'  <link name="{name}">\n{inertial(mass, (0.0, 0.0, 0.0), M.tensor(i, i, i))}\n  </link>')
        links[name] = []

    def motor(j: RJoint) -> None:
        if j.driver is None:
            return
        d = r.nodes[j.driver[0]].drives[j.driver[1]]
        where = f"joints/{j.name}"
        if j.name in led:
            out.note(where, f"a {d.control} drive; ros2_control takes no commands on a mimic joint", "dropped")
            return
        if d.control != "torque":
            out.note(where, f"a {d.control} drive; the URDF converter writes torque motors only", "dropped")
            return
        if d.action_range is not None:
            out.note(where, "the action range; URDF has none", "dropped")
        if d.time_constant:
            out.note(where, "drive time_constant", "dropped")
        trans_xml.append(
            f'  <transmission name="{j.name}.transmission">\n'
            "    <type>transmission_interface/SimpleTransmission</type>\n"
            f'    <joint name="{j.name}"><hardwareInterface>hardware_interface/EffortJointInterface'
            "</hardwareInterface></joint>\n"
            f'    <actuator name="{j.name}"><mechanicalReduction>{f(d.gear)}</mechanicalReduction></actuator>\n'
            "  </transmission>")
        drivers[j.name], gears[j.name] = j.driver, d.gear

    def joint(j: RJoint, parent: str, child: str, origin: Tf, axis) -> None:
        where = f"joints/{j.name}"
        if j.type not in ("revolute", "continuous", "prismatic"):
            out.refuse(where, f"a {j.type} joint; the URDF converter does not write it yet")
            return
        kind = j.type if j.type != "revolute" or j.limit is not None else "continuous"
        lines = [f'  <joint name="{j.name}" type="{kind}">', f'    <parent link="{parent}"/>',
                 f'    <child link="{child}"/>', f"    {_origin(origin)}", f'    <axis xyz="{v(axis)}"/>']
        d = r.nodes[j.driver[0]].drives[j.driver[1]] if j.driver else None
        effort = d.effort if d is not None and d.effort is not None else None
        velocity = d.velocity if d is not None and d.velocity is not None else None
        if kind != "continuous" or effort is not None or velocity is not None:
            if kind != "continuous" and (effort is None or velocity is None):
                out.note(where, f"a limited joint needs effort and velocity; unstated ones are {UNLIMITED}",
                         "default")
            lim = f'effort="{f(UNLIMITED if effort is None else effort)}" ' \
                  f'velocity="{f(UNLIMITED if velocity is None else velocity)}"'
            if kind != "continuous":
                lo, hi = j.limit if j.limit is not None else (-UNLIMITED, UNLIMITED)
                lim = f'lower="{f(lo)}" upper="{f(hi)}" ' + lim
            lines.append(f"    <limit {lim}/>")
        dyn = j.dynamics
        if dyn.get("damping") or dyn.get("friction"):
            lines.append(f'    <dynamics damping="{f(dyn.get("damping", 0.0))}" '
                         f'friction="{f(dyn.get("friction", 0.0))}"/>')
        if j.name in led:
            lines.append(f"    {mimic(led, j.name)}")
        if dyn.get("armature"):
            out.note(where, "armature; URDF has none", "dropped")
        if dyn.get("stiffness"):
            gazebo_xml.append(f'  <gazebo reference="{j.name}">\n'
                              f'    <springStiffness>{f(dyn["stiffness"])}</springStiffness>\n'
                              f'    <springReference>{f(dyn.get("spring_ref", 0.0))}</springReference>\n'
                              "  </gazebo>")
            out.note(where, "joint stiffness, in <gazebo> only", "emulated")
        lines.append("  </joint>")
        joint_xml.append("\n".join(lines))
        joints[j.name] = (parent, child)
        motor(j)

    def geometry(s: RShape, where: str) -> list[tuple[str, Tf]]:
        """`(geometry element, frame in the shape frame)` for one shape: a capsule is three."""
        d = s.dims
        if s.kind == "box":
            return [(f'<box size="{v(d["size"])}"/>', Tf())]
        if s.kind == "sphere":
            return [(f'<sphere radius="{f(d["radius"])}"/>', Tf())]
        if s.kind == "cylinder":
            return [(f'<cylinder radius="{f(d["radius"])}" length="{f(d["length"])}"/>', Tf())]
        if s.kind == "capsule":
            out.note(where, "a capsule, as a cylinder and two spheres", "emulated")
            rad, h = d["radius"], d["length"] / 2
            ball = f'<sphere radius="{f(rad)}"/>'
            return [(f'<cylinder radius="{f(rad)}" length="{f(d["length"])}"/>', Tf()),
                    (ball, Tf(p=(0.0, 0.0, h))), (ball, Tf(p=(0.0, 0.0, -h)))]
        if s.kind == "mesh":
            src = mesh_path(s)
            rel = d["path"] if s.base is not None else src.name
            assets[rel] = src
            return [(f'<mesh filename="{rel}" scale="{v(d["scale"])}"/>', Tf())]
        out.note(where, f"a {s.kind} shape", "dropped")
        return []

    def shapes(tag: str, m: str, T: Tf, items) -> list[str]:
        lines = []
        for i, s in enumerate(items):
            where = f"nodes/{m}/body/{'collision' if tag == 'collision' else 'visual'}/{i}"
            for k, (g, G) in enumerate(geometry(s, where)):
                name = f"{m}.{tag}{i}" + (f".{k}" if k else "")
                mat = ""
                if tag == "visual" and s.color is not None:
                    rgba = s.color if len(s.color) == 4 else (*s.color, 1.0)
                    mat = f'\n      <material name="{name}"><color rgba="{v(rgba)}"/></material>'
                lines.append(f'    <{tag} name="{name}">\n      {_origin(T * s.frame * G)}\n'
                             f"      <geometry>{g}</geometry>{mat}\n    </{tag}>")
            if tag == "visual" and s.texture is not None:
                out.note(where, "a texture", "dropped")
            if tag == "collision" and s.kind == "mesh":
                out.note(where, f"mesh convex {s.dims['convex']!r}; URDF leaves it to the loader", "dropped")
        return lines

    # links in tree order
    for ln in list(t.links):
        members = t.members(ln)
        parts = [M.transformed(r.nodes[m].body.mass, T) for m, T in members
                 if r.nodes[m].body is not None and r.nodes[m].body.mass is not None]
        if parts:
            mp = M.combine(parts)
            body = [inertial(mp.mass, mp.com, mp.inertia)]
        else:
            feats, where = ((r.edges[t.tree_link[ln][0]].features, f"edges/{t.tree_link[ln][0]}")
                            if ln in t.tree_link else (r.nodes[ln].features, f"nodes/{ln}"))
            mass, i = stage(feats, TARGET, where, out)
            body = [inertial(mass, (0.0, 0.0, 0.0), M.tensor(i, i, i))]
        collisions, written = [], []
        for m, T in members:
            b = r.nodes[m].body
            if b is None:
                continue
            if b.deformable is not None:
                out.note(f"nodes/{m}/body", "a deformable body is not in URDF", "dropped")
                continue
            body += shapes("visual", m, T, b.visual if b.visual else b.collision)
            c = shapes("collision", m, T, b.collision)
            body += c
            collisions += [x.split('"')[1] for x in c]
            for i, s in enumerate(b.collision):
                where = f"nodes/{m}/body/collision/{i}"
                if s.kind != "ellipsoid":
                    written.append((where, s))
                fr = s.friction or {}
                for k in ("torsional", "rolling"):
                    if k in fr:
                        out.note(where, f"{k} friction", "dropped")
                if "dynamic" in fr and fr.get("static", fr["dynamic"]) != fr["dynamic"]:
                    out.note(where, "dynamic friction; Gazebo's tags have one coefficient (the static one)",
                             "dropped")
                if s.restitution is not None:
                    out.note(where, "restitution; Gazebo's URDF tags have none", "dropped")
                if s.group != "default":
                    out.note(where, f"collision group {s.group}", "dropped")
                for k in ("margin", *(f"mujoco.{x}" for x in s.mujoco), *(f"vsim.{x}" for x in s.vsim)):
                    if k != "margin" or s.margin is not None:
                        out.note(where, f"{k}; URDF has no such setting", "dropped")
        link_xml.append(f'  <link name="{ln}">\n' + "\n".join(body) + "\n  </link>")
        gz = ["    <selfCollide>true</selfCollide>"]
        contact = {}
        for k in ("friction", "contact"):
            vals = [getattr(s, k) or {} for _, s in written]
            contact[k] = next((x for x in vals if x), {})
            if any(x != contact[k] for x in vals):
                out.note(f"links/{ln}", f"{k} differs between the link's shapes; Gazebo takes one per link "
                                        "(the first stated)", "emulated")
        mu = contact["friction"].get("static", contact["friction"].get("dynamic"))
        if mu is not None:
            gz += [f"    <mu1>{f(mu)}</mu1>", f"    <mu2>{f(mu)}</mu2>"]
        gz += [f"    <{tag}>{f(contact['contact'][k])}</{tag}>" for k, tag in (("stiffness", "kp"), ("damping", "kd"))
               if k in contact["contact"]]
        for where, s in written:
            contact_defaults(contact["friction"], s.restitution, contact["contact"], where, "the loader", out)
        for m, T in members:
            for sid, site in r.nodes[m].sites.items():
                if site.sensor is None:
                    continue
                name, where = f"{m}.{sid}", f"nodes/{m}/sites/{sid}"
                if site.sensor["kind"] != "touch":
                    out.note(where, f"a {site.sensor['kind']} sensor", "dropped")
                    continue
                if site.sensor["noise"]:
                    out.note(where, "sensor noise", "dropped")
                refs = "".join(f"<collision>{c}</collision>" for c in collisions)
                gz.append(f'    <sensor name="{name}" type="contact"><contact>{refs}</contact></sensor>')
                sensors[name] = ln
        gazebo_xml.append(f'  <gazebo reference="{ln}">\n' + "\n".join(gz) + "\n  </gazebo>")

    # the anchor: a world link and a stage after every joint but the last
    anchor = base.anchor
    if anchor is not None:
        link_xml.insert(0, f'  <link name="{WORLD}"/>')
        if not anchor.joints:
            name = f"{base.id}.anchor"
            joint_xml.append(f'  <joint name="{name}" type="fixed">\n    <parent link="{WORLD}"/>\n'
                             f'    <child link="{base.id}"/>\n    {_origin(anchor.frame)}\n  </joint>')
            joints[name] = (WORLD, base.id)
        at = WORLD
        for k, j in enumerate(anchor.joints):
            last = k == len(anchor.joints) - 1
            child = base.id if last else f"{j.name}.stage"
            if not last:
                stage_link(child, base.features, f"nodes/{base.id}")
            origin = anchor.frame if last else Tf()
            axis = Tf(origin.R).inverse().rotate(j.axis) if j.axis is not None else None
            joint(j, at, child, origin, axis)
            at = child

    # edge joints, stages between joints in series
    for ln, (eid, plink) in t.tree_link.items():
        e = r.edges[eid]
        rel = Tf(p=t.joint_origin(ln))
        if not e.joints:
            joint_xml.append(f'  <joint name="{eid}" type="fixed">\n    <parent link="{plink}"/>\n'
                             f'    <child link="{ln}"/>\n    {_origin(rel)}\n  </joint>')
            joints[eid] = (plink, ln)
            continue
        R = t.port_rotation(r, ln)
        at = plink
        for k, j in enumerate(e.joints):
            last = k == len(e.joints) - 1
            child = ln if last else f"{j.name}.stage"
            if not last:
                stage_link(child, e.features, f"edges/{eid}")
            joint(j, at, child, rel if k == 0 else Tf(), axis_in_base(R, j.axis))
            at = child

    # what VSim and MuJoCo skip themselves (a joint's two links) needs nothing; other exclusions are lost
    adjacent = {frozenset(x) for x in joints.values()}
    for pair in sorted(r.collision.excluded, key=sorted):
        a, b = (t.link_of.get(n) for n in sorted(pair))
        if a is None or b is None or a == b or frozenset((a, b)) in adjacent:
            continue
        out.note(f"collision/{a}-{b}", "a collision exclusion between non-adjacent links", "dropped")
    lost_collisions(r, t, lambda a, b: frozenset((a, b)) in adjacent, out)
    for j in (j for e in r.edges.values() for j in e.joints):
        for k in j.mujoco:
            out.note(f"joints/{j.name}", f"mujoco.{k}; URDF has no such setting", "dropped")
    for k, x in r.settings.items():
        if x:
            out.note(f"settings/mujoco/{k}", f"mujoco.{k}; URDF has no such setting", "dropped")
    out.check()

    parts = [f'<robot name="{base.id}">',
             '  <mujoco><compiler discardvisual="false" fusestatic="false" strippath="false"/></mujoco>',
             *link_xml, *joint_xml, *trans_xml, *gazebo_xml, "</robot>"]
    return URDFBody("\n".join(parts), base.id, anchor is not None, dict(t.link_of), links, joints, drivers, gears,
                    sensors, assets, sidecar(r, TARGET, VERSION, out))


def save(body: URDFBody, path: Union[str, Path]) -> Path:
    """Write `body` to `path`, its meshes beside it (at their paths in the file; an ASCII STL written binary) and
    its sidecar to `<path>.json`. Returns `path`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.xml + "\n")
    _copy_assets(body.assets, path.parent)
    Path(f"{path}.json").write_text(json.dumps(body.sidecar, indent=1) + "\n")
    return path
