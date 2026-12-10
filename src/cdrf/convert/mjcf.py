"""The MJCF converter (SPEC §11.6): one graph as one MuJoCo model file holding only the robot, plus its sidecar.

The bodies are the tree converters' links (`_common`), each frame parallel to the base node's. Joints in series (a
double joint, an anchor's joints) are several joints in one body, so MJCF needs no stages. Every body's inertial is
written out from the resolved mass properties (`inertiafromgeom="false"`), so MuJoCo's own mesh inertia is never
used. Contact and solver settings stay MuJoCo's defaults unless the graph states them (friction, soft contact), but
couplings are stiffer (`_COUPLING`). No floor, light or `<option>`: attach the robot to a scene (`MjSpec.attach`,
`<include>`).

Meshes are referenced by their path relative to the document's base; `save` copies them beside the file.
"""
from __future__ import annotations

import json
import math
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

from .. import inertia as M
from ..frames import Tf
from ..model import CDRF, VERSION
from ..resolve import RDrive, Resolved, RHyperedge, RJoint, RNode, RShape, resolve
from ._common import (Out, axis_in_base, contact_defaults, f, followers, lost_collisions, mesh_path, sidecar,
                      stage, tree, v)

TARGET = "mjcf"
UNLIMITED = 3.4e38
_FRICTION = {"sliding": 1.0, "torsional": 0.005, "rolling": 0.0001}  # MuJoCo's defaults
_COUPLING = {"solref": (0.004, 1.0), "solimp": (0.999, 0.999, 0.001)}  # MuJoCo's defaults let the ratio drift
_SENSORS = {"touch": ["touch"], "force": ["force"], "torque": ["torque"], "imu": ["accelerometer", "gyro"],
            "magnetometer": ["magnetometer"], "velocimeter": ["velocimeter"], "frame": ["framepos", "framequat"]}


@dataclass
class MJCFBody:
    """One converted graph.

    - `xml`: the MJCF file.
    - `name`: the model and its root body, the base node's id.
    - `fixed`: whether the base is attached to the world (anchored) rather than free.
    - `link_of`: node id → the body it is in.
    - `links`: body → its node ids, head first.
    - `joints`: joint name → its body, anchor joints included.
    - `drivers`: joint name → `(node id, drive name)` of the drive turning it.
    - `gears`: joint, tendon or slider-crank name → its actuator's gear: 1 for a position or velocity drive.
    - `sensors`: sensor name → `(body, site name)`; an imu or frame site gives two (`.acc`/`.gyro`, `.pos`/`.quat`).
    - `assets`: path in the file → the mesh file it is copied from on `save`.
    - `sidecar`: SPEC §11.4.
    """
    xml: str
    name: str
    fixed: bool
    link_of: dict[str, str]
    links: dict[str, list[str]]
    joints: dict[str, str]
    drivers: dict[str, tuple[str, str]]
    gears: dict[str, float]
    sensors: dict[str, tuple[str, str]]
    assets: dict[str, Path]
    sidecar: dict = field(default_factory=dict)


def _wxyz(R) -> str:
    x, y, z, w = Tf(R).quat
    return v((w, x, y, z))


def _range(lo: float, hi: float) -> str:
    """A range MuJoCo keeps: it ignores one whose ends are equal, so that one is made 1e-9 wide, downwards."""
    return v((lo - 1e-9 * max(1.0, abs(lo)) if lo == hi else lo, hi))


def convert(r: Union[Resolved, CDRF], strict: bool = False, keep_bodies: bool = False) -> MJCFBody:
    """Convert a resolved graph (or a document, resolved first) to MJCF.

    - `r`: the graph.
    - `strict`: refuse anything MJCF would drop or emulate, instead of reporting it.
    - `keep_bodies`: keep the source robot's bodies: every node with a body is its own MuJoCo body, even across a
      rigid edge, and an edge's joints all sit on its child body, with no stage bodies between them.

    Raises `ValidationError` naming every refusal: a cycle, several components, an anchored node besides the base,
    a jointed edge entered from its child, a joint type MJCF has no element for.
    """
    if isinstance(r, CDRF):
        r = resolve(r)
    out = Out(strict)
    t = tree(r, "MJCF", out, ("coupling", "fixed_tendon", "spatial_tendon", "slider_crank"), keep_bodies)
    led = followers(r, out)
    base = r.nodes[t.base]
    meshes: dict[tuple, str] = {}  # (path, scale) → asset name
    assets: dict[str, Path] = {}
    asset_xml, tendon_xml, actuator_xml, sensor_xml = [], [], [], []
    routed = {(step, n, s) for h in r.hyperedges.values() for step, n, s in h.route}  # what hyperedges use
    routed |= {("site", *end) for h in r.hyperedges.values() for end in (h.crank, h.slider) if end is not None}
    joints, drivers, gears, sensors = {}, {}, {}, {}
    separate_visuals = any(n.body is not None and n.body.visual is not n.body.collision and n.body.visual
                           for n in r.nodes.values())
    bits = _collision_bits(r, out)

    def actuator(d: RDrive, name: str, target: str, where: str, force: Optional[tuple] = None) -> bool:
        """Write drive `d` as actuator `name`; whether it was written.

        - `target`: the XML attributes naming what it acts on.
        - `force`: the least and greatest force it may put on that; `None` when the joint holds its limits.
        """
        servo, gains = d.control in ("position", "velocity"), d.gains or {}
        if not servo and d.control != "torque":
            out.note(where, f"a {d.control} drive; the MJCF converter doesn't write it", "dropped")
            return False
        if servo and "kp" not in gains:
            out.note(where, f"a {d.control} drive without kp", "dropped")
            return False
        if d.time_constant:
            out.note(where, "drive time_constant", "dropped")
        if servo:  # the action is the target; MuJoCo's gear would scale the measured position or speed too
            if d.gear != 1:
                out.note(where, f"gear; a {d.control} drive's action is its target", "dropped")
            for k in ("ki",) if d.control == "position" else ("kd", "ki"):
                if gains.get(k):
                    out.note(where, f"{k}; MuJoCo's {d.control} actuator has none", "dropped")
        if d.control == "position":
            tag, attrs = "position", f'kp="{f(gains["kp"])}" kv="{f(gains.get("kd", 0.0))}"'
        elif d.control == "velocity":
            tag, attrs = "velocity", f'kv="{f(gains["kp"])}"'
        else:
            tag, attrs = "motor", f'gear="{f(d.gear)}"'
        gear = 1.0 if servo else d.gear
        if force is not None and gear:  # MuJoCo limits the force before its gear scales it
            attrs += f' forcerange="{_range(*sorted(x / gear for x in force))}"'
        rng = "" if d.action_range is None else f' ctrlrange="{_range(*d.action_range)}"'
        actuator_xml.append(f'    <{tag} name="{name}" {target} {attrs}{rng}/>')
        gears[name] = gear
        return True

    def tendon(h: RHyperedge) -> None:
        where, spatial = f"hyperedges/{h.id}", h.kind == "spatial_tendon"
        attrs = [f'name="{h.id}"']
        if h.stiffness:  # a cord only pulls: no force up to its rest length
            rest = h.rest_length or 0.0
            attrs.append(f'stiffness="{f(h.stiffness)}" springlength="{v((0.0, rest) if spatial else (rest,))}"')
        if h.damping:
            attrs.append(f'damping="{f(h.damping)}"')
        if h.limit is not None:
            attrs.append(f'range="{_range(*h.limit)}"')
        if spatial:
            path = [f'<geom geom="{n}.{s}.wrap"/>' if step == "wrap" else f'<site site="{n}.{s}"/>'
                    for step, n, s in h.route]
        else:
            coefs: dict[str, float] = {}
            for e, k, coef in h.joints:
                coefs[f"{e}/{k}"] = coefs.get(f"{e}/{k}", 0.0) + coef
            path = [f'<joint joint="{n}" coef="{f(coef)}"/>' for n, coef in coefs.items()]
        tag = "spatial" if spatial else "fixed"
        tendon_xml.extend([f'    <{tag} {" ".join(attrs)}>', *(f"      {p}" for p in path), f"    </{tag}>"])
        if h.drive is not None:
            drive(h, f'tendon="{h.id}"')

    def drive(h: RHyperedge, target: str) -> None:
        """Write `h`'s drive as an actuator named after it; `target` as in `actuator`."""
        d, where = h.drive, f"hyperedges/{h.id}"
        if d.transmission != "joint":
            out.note(where, "a site-transmission drive", "dropped")
            return
        most = UNLIMITED if d.effort is None else d.effort
        force = (-most, 0.0) if h.kind == "spatial_tendon" else None if d.effort is None else (-most, most)
        if actuator(d, h.id, target, where, force) and d.velocity is not None:
            out.note(where, "a velocity limit; MuJoCo has none", "dropped")

    def joint(j: RJoint, body: str, pos, axis, ind: str) -> str:
        where = f"joints/{j.name}"
        if j.type not in ("revolute", "continuous", "prismatic"):
            out.refuse(where, f"a {j.type} joint; the MJCF converter does not write it yet")
            return ""
        attrs = [f'name="{j.name}"', f'type="{"slide" if j.type == "prismatic" else "hinge"}"',
                 f'pos="{v(pos)}"', f'axis="{v(axis)}"']
        if j.limit is not None and j.type != "continuous":
            attrs.append(f'range="{_range(*j.limit)}"')
        dyn = j.dynamics
        for k, a in (("stiffness", "stiffness"), ("spring_ref", "springref"), ("damping", "damping"),
                     ("friction", "frictionloss"), ("armature", "armature")):
            if dyn.get(k):
                attrs.append(f'{a}="{f(dyn[k])}"')
        attrs += [f'{k}="{v(x)}"' for k, x in j.mujoco.items()]
        if j.driver is not None:
            d = r.nodes[j.driver[0]].drives[j.driver[1]]
            if d.effort is not None:
                attrs.append(f'actuatorfrcrange="{_range(-d.effort, d.effort)}"')
            if d.velocity is not None:
                out.note(where, "a velocity limit; MuJoCo has none", "dropped")
            if actuator(d, j.name, f'joint="{j.name}"', where):
                drivers[j.name] = j.driver
        joints[j.name] = body
        return f'{ind}<joint {" ".join(attrs)}/>'

    def shape(tag: str, s: RShape, T: Tf, where: str) -> Optional[str]:
        d = s.dims
        if s.kind == "box":
            g = f'type="box" size="{v(c / 2 for c in d["size"])}"'
        elif s.kind == "sphere":
            g = f'type="sphere" size="{f(d["radius"])}"'
        elif s.kind == "ellipsoid":
            g = f'type="ellipsoid" size="{v(d["radii"])}"'
        elif s.kind in ("cylinder", "capsule"):
            g = f'type="{s.kind}" size="{f(d["radius"])} {f(d["length"] / 2)}"'
        elif s.kind == "mesh":
            if d["convex"] != "hull":
                out.note(where, f"mesh convex {d['convex']!r}: MuJoCo collides the hull", "emulated")
            src = mesh_path(s)
            rel = d["path"] if s.base is not None else src.name
            key = (rel, tuple(d["scale"]))
            if key not in meshes:
                meshes[key] = f"{Path(rel).stem}.{len(meshes)}"
                assets[rel] = src
                asset_xml.append(f'    <mesh name="{meshes[key]}" file="{rel}" scale="{v(d["scale"])}"/>')
            g = f'type="mesh" mesh="{meshes[key]}"'
        else:
            out.note(where, f"a {s.kind} shape", "dropped")
            return None
        attrs = [f'class="{tag}"', g, f'pos="{v(T.p)}"', f'quat="{_wxyz(T.R)}"']
        if tag == "collision":
            contact_defaults(s.friction, s.restitution, s.contact, where, "MuJoCo", out)
            if s.friction:
                fr = s.friction
                slide = fr.get("dynamic", fr.get("static", _FRICTION["sliding"]))
                if fr.get("static") is not None and fr.get("dynamic") is not None and fr["static"] != fr["dynamic"]:
                    out.note(where, "static friction; MuJoCo has one sliding coefficient (the dynamic one)",
                             "dropped")
                spin = [fr.get(k, _FRICTION[k]) for k in ("torsional", "rolling")]
                attrs.append(f'friction="{v((slide, *spin))}"')
            if s.restitution is not None:
                out.note(where, "restitution; MuJoCo has no coefficient for it", "dropped")
            if "solref" in s.mujoco:
                if s.contact:
                    out.note(where, "contact stiffness and damping; `mujoco.solref` is written instead", "dropped")
            elif s.contact and len(s.contact) == 2:
                attrs.append(f'solref="{v((-s.contact["stiffness"], -s.contact["damping"]))}"')
            elif s.contact:
                out.note(where, f"contact {next(iter(s.contact))}; MuJoCo needs both stiffness and damping",
                         "dropped")
            if s.margin is not None:
                attrs.append(f'margin="{f(s.margin)}"')
            # condim and priority are integers; the rest are vectors
            attrs += [f'{k}="{v(x)}"' if isinstance(x, tuple) else f'{k}="{int(x)}"' for k, x in s.mujoco.items()]
            for k in s.vsim:
                out.note(where, f"vsim.{k}; MuJoCo has no such setting", "dropped")
            if bits is not None:
                attrs.append(f'contype="{bits[s.group][0]}" conaffinity="{bits[s.group][1]}"')
        elif s.color is not None:
            attrs.append(f'rgba="{v(s.color if len(s.color) == 4 else (*s.color, 1.0))}"')
        if tag == "visual" and s.texture is not None:
            out.note(where, "a texture", "dropped")
        return " ".join(attrs)

    def inertial(ln: str, members) -> str:
        parts = [M.transformed(r.nodes[m].body.mass, T) for m, T in members
                 if r.nodes[m].body is not None and r.nodes[m].body.mass is not None]
        if parts:
            mp = M.combine(parts)
            e = M.entries(mp.inertia)
            diagonal = all(e[k] == 0 for k in ("ixy", "ixz", "iyz"))
            attr = "diaginertia" if diagonal else "fullinertia"
            keys = ("ixx", "iyy", "izz") if diagonal else ("ixx", "iyy", "izz", "ixy", "ixz", "iyz")
            inertia = v(e[k] for k in keys)
            return f'<inertial pos="{v(mp.com)}" mass="{f(mp.mass)}" {attr}="{inertia}"/>'
        if keep_bodies:
            return ""  # massless, as in the source; MuJoCo checks that whatever moves has mass
        feats, where = ((r.edges[t.tree_link[ln][0]].features, f"edges/{t.tree_link[ln][0]}")
                        if ln in t.tree_link else (r.nodes[ln].features, f"nodes/{ln}"))
        mass, i = stage(feats, "mujoco", where, out)
        return f'<inertial pos="0.0 0.0 0.0" mass="{f(mass)}" diaginertia="{v((i, i, i))}"/>'

    def body_xml(ln: str, depth: int) -> list[str]:
        ind = "  " * depth
        inner = ind + "  "
        members = t.members(ln)
        lines = []
        if ln == t.base:
            anchor = base.anchor
            if anchor is None:
                lines += [f'{ind}<body name="{ln}" pos="0.0 0.0 0.0">', f"{ind}  <freejoint/>"]
            else:  # a stage after every joint but the last, at the world origin
                feats, where = base.features, f"nodes/{base.id}"
                lines += chain(anchor.joints, (0.0, 0.0, 0.0), ln, anchor.frame, lambda a: a, feats, where, ind)
        else:
            eid, _ = t.tree_link[ln]
            e = r.edges[eid]
            R = t.port_rotation(r, ln)
            lines += chain(e.joints, t.joint_origin(ln), ln, None, lambda a: axis_in_base(R, a), e.features,
                           f"edges/{eid}", ind)
        n_open = opened[0]
        ind = "  " * (depth + n_open)
        inner = ind + "  "
        if (inr := inertial(ln, members)):
            lines.append(inner + inr)
        for m, T in members:
            b = r.nodes[m].body
            if b is None:
                continue
            if b.deformable is not None:
                out.note(f"nodes/{m}/body", "a deformable body (MJCF flex) is not written yet", "dropped")
                continue
            for i, s in enumerate(b.collision):
                g = shape("collision", s, T * s.frame, f"nodes/{m}/body/collision/{i}")
                if g is not None:
                    lines.append(f'{inner}<geom name="{m}.collision{i}" {g}/>')
            if b.visual is not b.collision:
                for i, s in enumerate(b.visual):
                    g = shape("visual", s, T * s.frame, f"nodes/{m}/body/visual/{i}")
                    if g is not None:
                        lines.append(f'{inner}<geom name="{m}.visual{i}" {g}/>')
        for m, T in members:
            for sid, site in r.nodes[m].sites.items():
                name, where, F = f"{m}.{sid}", f"nodes/{m}/sites/{sid}", T * site.frame
                at = f'pos="{v(F.p)}" quat="{_wxyz(F.R)}"'
                if ("wrap", m, sid) in routed:
                    kind, d = site.wrap
                    size = f(d["radius"])
                    if kind == "cylinder":
                        size += f' {f(d["length"] / 2)}'
                        out.note(where, "a wrap cylinder's length; MuJoCo's has no ends", "dropped")
                    lines.append(f'{inner}<geom name="{name}.wrap" class="visual" type="{kind}" size="{size}" {at}/>')
                kind = site.sensor["kind"] if site.sensor is not None else None
                if kind is not None and kind not in _SENSORS:
                    out.note(where, f"a {kind} sensor", "dropped")
                    kind = None
                if kind is None:
                    if ("site", m, sid) in routed:
                        lines.append(f'{inner}<site name="{name}" {at}/>')
                    continue
                size = r.nodes[m].features.get("mujoco:touch_radius") or _reach(r, t, ln, F.p)
                lines.append(f'{inner}<site name="{name}" {at} size="{f(size)}"/>')
                if site.sensor["noise"]:
                    out.note(where, "sensor noise; MuJoCo stores it but does not apply it", "dropped")
                tags = _SENSORS[kind]
                suffixes = [""] if len(tags) == 1 else [".acc", ".gyro"] if kind == "imu" else [".pos", ".quat"]
                for tag, suffix in zip(tags, suffixes):
                    ref = (f'objtype="site" objname="{name}"' if tag.startswith("frame") else f'site="{name}"')
                    sensor_xml.append(f'    <{tag} name="{name}{suffix}" {ref}/>')
                    sensors[name + suffix] = (ln, name)
        for child in [c for c, (_, p) in t.tree_link.items() if p == ln]:
            lines += body_xml(child, depth + n_open + 1)
        lines.append(f"{ind}</body>")
        for k in range(n_open):
            lines.append("  " * (depth + n_open - 1 - k) + "</body>")
        return lines

    def chain(js, pos, ln: str, last: Optional[Tf], axis, feats: dict, where: str, ind: str) -> list[str]:
        """Open a stage body per joint but the last, then `ln`'s body: the first at `pos` (in its parent's
        frame), the last at `last` from its stage (`ln`'s own `pos` when there are no stages); `axis` maps a joint
        axis into body axes. Sets `opened[0]` to the number of stage bodies opened."""
        lines, opened[0] = [], 0
        if not js:
            return [f'{ind}<body name="{ln}" pos="{v(pos)}">']
        if keep_bodies:
            # MuJoCo applies a body's joints in order, as stages would, without their mass
            F = last if last is not None else Tf(p=pos)
            quat = "" if F.close(Tf(p=F.p)) else f' quat="{_wxyz(F.R)}"'
            lines.append(f'{ind}<body name="{ln}" pos="{v(F.p)}"{quat}>')
            for j in js:
                ax = axis(j.axis) if j.axis is not None else None
                if ax is not None and last is not None:
                    ax = Tf(F.R).inverse().rotate(ax)
                lines.append(joint(j, ln, (0.0, 0.0, 0.0), ax, f"{ind}  "))
            return lines
        for k, j in enumerate(js):
            is_last = k == len(js) - 1
            here = "  " * opened[0]
            name = ln if is_last else f"{j.name}.stage"
            F = last if is_last and last is not None else Tf(p=pos if k == 0 else (0.0, 0.0, 0.0))
            quat = "" if F.close(Tf(p=F.p)) else f' quat="{_wxyz(F.R)}"'
            lines.append(f'{ind}{here}<body name="{name}" pos="{v(F.p)}"{quat}>')
            ax = axis(j.axis) if j.axis is not None else None
            if ax is not None and is_last and last is not None:
                ax = Tf(F.R).inverse().rotate(ax)
            lines.append(joint(j, name, (0.0, 0.0, 0.0), ax, f"{ind}{here}  "))
            if not is_last:
                mass, i = stage(feats, "mujoco", where, out)
                lines.append(f'{ind}{here}  <inertial pos="0.0 0.0 0.0" mass="{f(mass)}" '
                             f'diaginertia="{v((i, i, i))}"/>')
                opened[0] += 1
        return lines

    opened = [0]
    world = body_xml(t.base, 2)
    for h in r.hyperedges.values():
        if h.kind in ("fixed_tendon", "spatial_tendon"):
            tendon(h)
        elif h.kind == "slider_crank":  # only an actuator: the rod constrains nothing
            crank, slider = (".".join(end) for end in (h.crank, h.slider))
            drive(h, f'cranksite="{crank}" slidersite="{slider}" cranklength="{f(h.rod_length)}"')

    welded = base.anchor is not None and not base.anchor.joints

    welds: dict[str, str] = {}
    overs: dict[str, Optional[str]] = {}

    def weld(link: str) -> str:
        if link not in welds:
            welds[link] = t.weld(r, link)
        return welds[link]

    def over(w: str) -> Optional[str]:
        """The weld `w` hangs on, `None` for the world or a stage."""
        if w not in overs:
            overs[w] = None if w == t.base or len(r.edges[t.tree_link[w][0]].joints) > 1 else weld(t.tree_link[w][1])
        return overs[w]

    def skips(a: str, b: str) -> bool:
        """Whether MuJoCo skips `a`-`b` itself: rigidly joined, or one's weld hangs on the other's, unless that is
        the world's."""
        wa, wb = weld(a), weld(b)
        return wa == wb or (not (welded and t.base in (wa, wb)) and (over(wa) == wb or over(wb) == wa))

    # exclusions, except between a body and its parent where MuJoCo already skips them
    parent = {ln: p for ln, (_, p) in t.tree_link.items()}
    exclude = []
    for pair in sorted(r.collision.excluded, key=sorted):
        a, b = sorted(t.link_of.get(n) for n in pair) if all(n in t.link_of for n in pair) else (None, None)
        if a is None or a == b or ((parent.get(a) == b or parent.get(b) == a) and skips(a, b)):
            continue
        if (a, b) not in exclude:
            exclude.append((a, b))
    lost_collisions(r, t, lambda a, b: skips(a, b) or (a, b) in exclude, out)
    out.check()

    coll_group = ' group="3"' if separate_visuals else ""
    parts = [f'<mujoco model="{base.id}">',
             '  <compiler angle="radian" inertiafromgeom="false" autolimits="true"/>',
             *([f'  <option integrator="{r.settings["integrator"]}"/>'] if r.settings.get("integrator") else []),
             "  <default>",
             f'    <default class="collision"><geom{coll_group}/></default>',
             '    <default class="visual"><geom contype="0" conaffinity="0" group="1"/></default>',
             "  </default>"]
    if asset_xml:
        parts += ["  <asset>", *asset_xml, "  </asset>"]
    parts += ["  <worldbody>", *world, "  </worldbody>"]
    if exclude:
        parts += ["  <contact>", *(f'    <exclude body1="{a}" body2="{b}"/>' for a, b in exclude), "  </contact>"]
    if tendon_xml:
        parts += ["  <tendon>", *tendon_xml, "  </tendon>"]
    if led:
        parts.append("  <equality>")
        given = r.settings.get("coupling", {})
        stiff = " ".join(f'{k}="{v(given.get(k, x))}"' for k, x in _COUPLING.items())
        for b, (a, h) in led.items():
            parts.append(f'    <joint name="{h.id}" joint1="{b}" joint2="{a}" '
                         f'polycoef="{v((h.offset, h.ratio, 0.0, 0.0, 0.0))}" {stiff}/>')
            if len(given) < len(_COUPLING):
                out.note(f"hyperedges/{h.id}", f"coupling stiffness {stiff}", "default")
        parts.append("  </equality>")
    if actuator_xml:
        parts += ["  <actuator>", *actuator_xml, "  </actuator>"]
    if sensor_xml:
        parts += ["  <sensor>", *sensor_xml, "  </sensor>"]
    parts.append("</mujoco>")
    return MJCFBody("\n".join(parts), base.id, base.anchor is not None, dict(t.link_of),
                    {k: list(x) for k, x in t.links.items()}, joints, drivers, gears, sensors, assets,
                    sidecar(r, TARGET, VERSION, out))


def _collision_bits(r: Resolved, out: Out) -> Optional[dict]:
    """Each collision group's `(contype, conaffinity)` (SPEC §9.1), or `None` when the space has no groups.

    Bit 0 is `world`, matching MuJoCo's default scene geoms (1, 1); each group has a bit of its own, and its
    affinity holds the bits of the groups it lists, so two shapes touch when either lists the other. `default` lists
    everything."""
    named = sorted(r.collision.groups)
    if not named:
        return None
    if len(named) > 30:
        out.refuse("collision/groups", f"{len(named)} collision groups; MuJoCo has 31 bits besides the world's")
        return None
    bit = {"world": 1, "default": 2, **{g: 4 << i for i, g in enumerate(named)}}
    every = sum(bit.values())
    bits = {"default": (2, every)}
    for g in named:
        bits[g] = (bit[g], sum(bit[x] for x in r.collision.groups[g] if x in bit))
    return bits


def save(body: MJCFBody, path: Union[str, Path]) -> Path:
    """Write `body` to `path`, its meshes beside it (at their paths in the file) and its sidecar to
    `<path>.json`. Returns `path`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.xml + "\n")
    _copy_assets(body.assets, path.parent)
    Path(f"{path}.json").write_text(json.dumps(body.sidecar, indent=1) + "\n")
    return path


def _copy_assets(assets: dict[str, Path], root: Path) -> None:
    """Copy each mesh to `root / rel`; an ASCII STL is written binary, the only STL MuJoCo reads."""
    for rel, src in assets.items():
        dst = root / rel
        if dst.resolve() == Path(src).resolve():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        with open(src, "rb") as fh:
            ascii_stl = Path(src).suffix.lower() == ".stl" and fh.read(5).lower() == b"solid" and _is_ascii(src)
        if ascii_stl:
            M._mesh(str(src)).export(dst, file_type="stl")
        else:
            shutil.copyfile(src, dst)


def _is_ascii(path) -> bool:
    """Whether an STL that starts with `solid` is ASCII (a binary one may start so too: its size then fits its
    face count)."""
    size = Path(path).stat().st_size
    with open(path, "rb") as fh:
        head = fh.read(84)
    return len(head) < 84 or 84 + 50 * int.from_bytes(head[80:84], "little") != size


def _reach(r: Resolved, t, ln: str, p) -> float:
    """The radius about `p` (link frame) that holds every collision shape of link `ln`: a touch site's size, so it
    reads the link's contacts as VSim's per-link sensor does."""
    out = 0.0
    for m, T in t.members(ln):
        b = r.nodes[m].body
        for s in (b.collision if b is not None else ()):
            F = T * s.frame
            out = max(out, math.dist(F.p, p) + _extent(s))
    return out or 0.01


def _extent(s: RShape) -> float:
    """The radius about a shape's origin that holds it."""
    d = s.dims
    if s.kind == "box":
        return math.hypot(*d["size"]) / 2
    if s.kind == "sphere":
        return d["radius"]
    if s.kind == "ellipsoid":
        return max(d["radii"])
    if s.kind == "cylinder":
        return math.hypot(d["radius"], d["length"] / 2)
    if s.kind == "capsule":
        return d["radius"] + d["length"] / 2
    if s.kind == "mesh":
        import numpy as np
        vs = np.asarray(M._mesh(str(mesh_path(s))).vertices) * np.asarray(d["scale"])
        return float(np.linalg.norm(vs, axis=1).max())
    return 0.0
