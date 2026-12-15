"""Read a MuJoCo robot (MJCF) into a starting CDRF document (SPEC §15).

One node type and one node per body, one edge type and one edge per body below the root, so the graph is the robot
and the space holds only what the file shows. MuJoCo compiles the file first, so defaults, angles and `fromto` are
already resolved; the importer reads the compiled numbers, and the spec for what compiling drops (geom density).

Needs `mujoco`.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Optional, Union

from ..files import ValidationError, read
from ..model import CDRF, VERSION

_INTEGRATORS = {0: "Euler", 1: "RK4", 2: "implicit", 3: "implicitfast"}
_SOLREF = (0.02, 1.0)  # MuJoCo's defaults
_SOLIMP = (0.9, 0.95, 0.001, 0.5, 2.0)
_KINDS = ("sphere", "capsule", "cylinder", "box", "ellipsoid")


def _name(s: str) -> str:
    """`s` as a CDRF identifier."""
    s = re.sub(r"[^A-Za-z0-9_]", "_", s)
    return s if re.match(r"[A-Za-z_]", s) else f"_{s}"


def _num(x) -> float:
    """A float with float32 noise rounded away."""
    return float(f"{float(x):.9g}")


def _vec(xs) -> list:
    return [_num(x) for x in xs]


def _xyzw(wxyz) -> list:
    w, x, y, z = (float(c) for c in wxyz)
    return _vec((x, y, z, w))


def _rotate(wxyz, p):
    """`p` rotated by the quaternion `wxyz`."""
    w, x, y, z = (float(c) for c in wxyz)
    R = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [sum(R[i][k] * p[k] for k in range(3)) for i in range(3)]


def _frame(pos, wxyz) -> Optional[dict]:
    """A CDRF frame, or `None` for the identity."""
    f = {}
    if any(abs(float(c)) > 1e-12 for c in pos):
        f["xyz"] = _vec(pos)
    if abs(abs(float(wxyz[0])) - 1.0) > 1e-12:
        f["quat"] = _xyzw(wxyz)
    return f or None


def _volume(kind: str, size) -> float:
    r = float(size[0])
    if kind == "sphere":
        return 4 / 3 * math.pi * r ** 3
    if kind == "capsule":
        return math.pi * r * r * 2 * float(size[1]) + 4 / 3 * math.pi * r ** 3
    if kind == "cylinder":
        return math.pi * r * r * 2 * float(size[1])
    if kind == "box":
        return 8 * r * float(size[1]) * float(size[2])
    if kind == "ellipsoid":
        return 4 / 3 * math.pi * r * float(size[1]) * float(size[2])
    return 0.0


def _geometry(kind: str, size) -> dict:
    if kind == "sphere":
        return {"sphere": {"radius": _num(size[0])}}
    if kind in ("capsule", "cylinder"):
        return {kind: {"radius": _num(size[0]), "length": _num(2 * size[1])}}
    if kind == "box":
        return {"box": {"size": _vec(2 * c for c in size[:3])}}
    return {"ellipsoid": {"radii": _vec(size[:3])}}


class _Report:
    def __init__(self):
        self.entries: list[dict] = []
        self.refusals: list[str] = []

    def note(self, where: str, what: str):
        self.entries.append({"where": where, "what": what, "how": "dropped"})

    def refuse(self, where: str, what: str):
        self.refusals.append(f"{where}: {what}")


def read_mjcf(source: Union[str, Path, "mujoco.MjSpec"], name: Optional[str] = None) -> tuple[CDRF, list]:
    """Read a MuJoCo robot into a CDRF document whose graph is that robot.

    - `source`: an MJCF file, or a `mujoco.MjSpec` (a robot composed in code).
    - `name`: the space's name; `import/<model name>` when `None`.

    Returns `(document, report)`, the report listing what the file holds that CDRF doesn't (scene settings, tendons,
    equality constraints, ...). Raises `ValidationError` for what has no CDRF form: several robots, a mesh or plane
    on a robot, a free joint below the root, joints of one body at different points.
    """
    import mujoco

    spec = source if isinstance(source, mujoco.MjSpec) else mujoco.MjSpec.from_file(str(source))
    m = spec.compile()
    rep = _Report()
    roots = [b for b in range(1, m.nbody) if m.body_parentid[b] == 0]
    if len(roots) != 1:
        rep.refuse("worldbody", f"{len(roots)} bodies on the world; one robot has one")
        raise ValidationError(rep.refusals)
    root = roots[0]
    bname = {b: _name(m.body(b).name or f"body{b}") for b in range(m.nbody)}
    sbody = {b: spec.body(m.body(b).name) for b in range(1, m.nbody) if m.body(b).name}
    jname = {j: _name(m.joint(j).name or f"joint{j}") for j in range(m.njnt)}
    actuated = {}
    for a in range(m.nu):
        if m.actuator_trntype[a] != mujoco.mjtTrn.mjTRN_JOINT:
            rep.note(f"actuators/{m.actuator(a).name}", "an actuator that doesn't act on one joint")
            continue
        actuated.setdefault(int(m.actuator_trnid[a][0]), []).append(a)

    # --- shapes, materials, collision groups -------------------------------------------------------------
    def contact_key(g):
        return (tuple(_vec(m.geom_friction[g])), int(m.geom_condim[g]), tuple(_vec(m.geom_solimp[g])),
                tuple(_vec(m.geom_solref[g])), _num(m.geom_margin[g]), int(m.geom_priority[g]))

    shapes = {}  # body → ([(geom, collision shape dict)], [visual dicts])
    for b in range(1, m.nbody):
        coll, vis = [], []
        sgeoms = sbody[b].geoms if b in sbody else []
        for k in range(m.body_geomnum[b]):
            g = m.body_geomadr[b] + k
            where = f"bodies/{bname[b]}/geoms/{k}"
            kind = mujoco.mjtGeom(m.geom_type[g]).name[len("mjGEOM_"):].lower()
            if kind not in ("sphere", "capsule", "cylinder", "box", "ellipsoid"):
                rep.refuse(where, f"a {kind} geom; the importer reads primitive shapes only")
                continue
            sg = sgeoms[k] if k < len(sgeoms) else None
            vol = _volume(kind, m.geom_size[g])
            mass = float(sg.mass) if sg is not None and not math.isnan(sg.mass) else (
                float(sg.density) * vol if sg is not None else 0.0)
            shape = {"frame": _frame(m.geom_pos[g], m.geom_quat[g]), **_geometry(kind, m.geom_size[g])}
            shape = {k_: x for k_, x in shape.items() if x is not None}
            rgba = _vec(m.geom_rgba[g])
            contacts = m.geom_contype[g] or m.geom_conaffinity[g]
            if not contacts and mass == 0.0:
                vis.append({**shape, "color": rgba})
                continue
            vis.append({**shape, "color": rgba})
            shape["density"] = _num(mass / vol) if vol else 0.0
            coll.append((g, shape))
        shapes[b] = (coll, vis)

    keys = Counter(contact_key(g) for coll, _ in shapes.values() for g, _ in coll)
    materials, mat_of = {}, {}
    for i, (key, _) in enumerate(keys.most_common()):
        fr, condim, solimp, solref, margin, priority = key
        mat = {"friction": {"dynamic": fr[0], "torsional": fr[1], "rolling": fr[2]}, "margin": margin,
               "mujoco": {"condim": condim, "solimp": list(solimp), "solref": list(solref)}}
        if priority:
            mat["mujoco"]["priority"] = priority
        materials[f"m{i}"] = mat
        mat_of[key] = f"m{i}"
    pairs = sorted({(int(m.geom_contype[g]), int(m.geom_conaffinity[g])) for coll, _ in shapes.values()
                    for g, _ in coll})
    groups = {}
    if pairs != [(1, 1)]:
        gname = {p: f"c{p[0]}_a{p[1]}" for p in pairs}
        for p in pairs:
            lists = [gname[q] for q in pairs if p[0] & q[1] or q[0] & p[1]]
            if p[0] & 1 or p[1] & 1:  # MuJoCo's scene geoms are contype 1, conaffinity 1
                lists.append("world")
            groups[gname[p]] = {"collides_with": lists}

    # --- node types -----------------------------------------------------------------------------------
    node_types, edge_types, nodes, edges = {}, {}, {}, {}
    children = {b: [c for c in range(1, m.nbody) if m.body_parentid[c] == b] for b in range(m.nbody)}
    in_port = {}
    for b in range(1, m.nbody):
        js = range(m.body_jntadr[b], m.body_jntadr[b] + m.body_jntnum[b])
        pts = {tuple(_vec(m.jnt_pos[j])) for j in js if m.jnt_type[j] != mujoco.mjtJoint.mjJNT_SLIDE}
        if len(pts) > 1:
            rep.refuse(f"bodies/{bname[b]}", "joints at different points of one body")
        in_port[b] = list(next(iter(pts))) if pts else [0.0, 0.0, 0.0]

    for b in range(1, m.nbody):
        n = bname[b]
        nt = {"ports": {}}
        if b != root:
            nt["ports"]["in"] = _frame(in_port[b], (1, 0, 0, 0)) or {}
        for c in children[b]:
            p = [float(m.body_pos[c][i]) + x for i, x in enumerate(_rotate(m.body_quat[c], in_port[c]))]
            nt["ports"][f"c_{bname[c]}"] = _frame(p, m.body_quat[c]) or {}
        coll, vis = shapes[b]
        body = {}
        if coll:
            body["collision"] = []
            for g, s in coll:
                s = dict(s)
                s["material"] = mat_of[contact_key(g)]
                if groups:
                    s["group"] = f"c{int(m.geom_contype[g])}_a{int(m.geom_conaffinity[g])}"
                body["collision"].append(s)
        if len(vis) > len(coll):  # visual-only geoms; otherwise the collision shapes are drawn
            body["visual"] = vis
        # Whatever MuJoCo compiled is the truth: when the shapes' densities don't give its mass (an <inertial>,
        # or a compiler rule), the body states the compiled inertial and the shapes add none.
        from_shapes = sum(s["density"] * _volume(next(k for k in s if k in _KINDS), m.geom_size[g])
                          for g, s in coll)
        if abs(from_shapes - float(m.body_mass[b])) > 1e-6 * max(1.0, float(m.body_mass[b])):
            Rq = m.body_iquat[b]
            d = [float(x) for x in m.body_inertia[b]]
            # the inertia in body axes: R diag(d) Rᵀ
            cols = [_rotate(Rq, e) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
            I = [[sum(cols[k][i] * d[k] * cols[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
            body["inertial"] = {"mass": _num(m.body_mass[b]), "com": _vec(m.body_ipos[b]),
                                "inertia": {"ixx": _num(I[0][0]), "iyy": _num(I[1][1]), "izz": _num(I[2][2]),
                                            "ixy": _num(I[0][1]), "ixz": _num(I[0][2]), "iyz": _num(I[1][2])}}
        if body:
            nt["body"] = body
        drives = {}
        for j in range(m.body_jntadr[b], m.body_jntadr[b] + m.body_jntnum[b]):
            for a in actuated.get(j, []):
                d = _drive(m, a, j, rep)
                if d is not None:
                    drives[jname[j]] = d
        if drives:
            nt["drives"] = drives
        sites = {}
        for s in range(m.nsite):
            if m.site_bodyid[s] == b:
                sites[_name(m.site(s).name or f"site{s}")] = _frame(m.site_pos[s], m.site_quat[s]) or {}
        for s in range(m.nsensor):
            if m.sensor_type[s] == mujoco.mjtSensor.mjSENS_TOUCH and m.site_bodyid[m.sensor_objid[s]] == b:
                sites[_name(m.site(m.sensor_objid[s]).name)]["sensor"] = {"kind": "touch"}
            elif m.site_bodyid[m.sensor_objid[s]] == b if m.sensor_objtype[s] == mujoco.mjtObj.mjOBJ_SITE else False:
                rep.note(f"sensors/{m.sensor(s).name}", "a sensor other than touch")
        if sites:
            nt["sites"] = sites
        if b == root:
            nt["root"] = True
            anchor = _anchor(m, b, jname, rep)
            if anchor is not None:
                nt["features"] = {"anchor": {"type": "anchor", "default": "source", "values": {"source": anchor}}}
        node_types[n] = nt
        nodes[n] = {"type": n}
        if b != root:
            p = m.body_parentid[b]
            joints = []
            for j in range(m.body_jntadr[b], m.body_jntadr[b] + m.body_jntnum[b]):
                jt = _joint(m, j, jname, actuated, rep)
                if jt is not None:
                    joints.append(jt)
            edge_types[n] = {"child_port": "in", "parent": bname[p], "parent_port": f"c_{n}", "child": n, "joints": joints}
            edges[n] = {"child_port": "in", "type": n, "parent": bname[p], "child": n, "parent_port": f"c_{n}"}

    # --- what the file holds beyond the robot ---------------------------------------------------------
    for what, count in (("tendons", m.ntendon), ("equality constraints", m.neq), ("keyframes", m.nkey)):
        if count:
            rep.note(what, f"{count} {what}")
    defaults = mujoco.MjModel.from_xml_string("<mujoco/>").opt
    for field in ("timestep", "gravity", "density", "viscosity", "wind", "impratio", "iterations",
                  "ls_iterations", "cone", "solver", "tolerance"):
        if not _same(getattr(m.opt, field), getattr(defaults, field)):
            rep.note(f"option/{field}", "a scene setting; it belongs to the task")
    excludes = []
    for e in range(m.nexclude):
        a, c = divmod(int(m.exclude_signature[e]), 1 << 16)
        excludes.append([bname[a], bname[c]])

    settings = {}
    if materials:
        settings["material"] = "m0"
    if m.opt.integrator != 0:
        settings["mujoco"] = {"integrator": _INTEGRATORS[int(m.opt.integrator)]}
    for nt in node_types.values():
        for s in nt.get("body", {}).get("collision", []):
            if s["material"] == "m0":
                del s["material"]
    space = {"name": name or f"import/{_name(spec.modelname or 'robot')}", "materials": materials}
    if settings:
        space["settings"] = settings
    space["node_types"] = node_types
    space["edge_types"] = edge_types
    if groups or excludes:
        space["collision"] = {k: x for k, x in (("groups", groups), ("exclude", excludes)) if x}
    if rep.refusals:
        raise ValidationError(rep.refusals)
    from ..hashing import space_hash
    doc = {"cdrf": VERSION, "space": space}
    h = space_hash(read(doc).space)
    doc["graphs"] = {"robot": {"space": {"name": space["name"], "hash": h}, "nodes": nodes, "edges": edges}}
    return read(doc), rep.entries


def _same(a, b) -> bool:
    try:
        return all(abs(float(x) - float(y)) < 1e-12 for x, y in zip(a, b))
    except TypeError:
        return abs(float(a) - float(b)) < 1e-12


def _joint(m, j: int, jname: dict, actuated: dict, rep: _Report) -> Optional[dict]:
    """Joint `j` as an edge type's joint."""
    import mujoco

    t = m.jnt_type[j]
    where = f"joints/{jname[j]}"
    if t == mujoco.mjtJoint.mjJNT_FREE:
        rep.refuse(where, "a free joint below the root")
        return None
    out = {"type": {int(mujoco.mjtJoint.mjJNT_HINGE): "revolute", int(mujoco.mjtJoint.mjJNT_SLIDE): "prismatic",
                    int(mujoco.mjtJoint.mjJNT_BALL): "spherical"}[int(t)]}
    out["driver"] = f"child.{jname[j]}" if actuated.get(j) else "none"
    if t != mujoco.mjtJoint.mjJNT_BALL:
        out["axis"] = _vec(m.jnt_axis[j])
    if m.jnt_limited[j]:
        lo, hi = (float(x) for x in m.jnt_range[j])
        out["limit"] = hi if t == mujoco.mjtJoint.mjJNT_BALL else [_num(lo), _num(hi)]
    elif t == mujoco.mjtJoint.mjJNT_HINGE:
        out["type"] = "continuous"
    d = m.jnt_dofadr[j]
    dyn = {"damping": m.dof_damping[d], "stiffness": m.jnt_stiffness[j], "friction": m.dof_frictionloss[d],
           "armature": m.dof_armature[d]}
    if t != mujoco.mjtJoint.mjJNT_BALL:
        q = m.jnt_qposadr[j]
        if m.jnt_stiffness[j]:
            dyn["spring_ref"] = m.qpos_spring[q] - m.qpos0[q]
        if abs(m.qpos0[q]) > 1e-12:
            rep.note(where, f"ref {_num(m.qpos0[q])}; CDRF's joints start at the pose the file draws")
    dyn = {k: _num(x) for k, x in dyn.items() if abs(float(x)) > 1e-12}
    if dyn:
        out["dynamics"] = dyn
    mj = {}
    if not _same(m.jnt_solref[j], _SOLREF):
        mj["solreflimit"] = _vec(m.jnt_solref[j])
    if not _same(m.jnt_solimp[j], _SOLIMP):
        mj["solimplimit"] = _vec(m.jnt_solimp[j])
    if mj:
        out["mujoco"] = mj
    if m.jnt_margin[j]:
        rep.note(where, "a joint margin")
    return out


def _drive(m, a: int, j: int, rep: _Report) -> Optional[dict]:
    """Actuator `a` (on joint `j`) as a drive."""
    import mujoco

    where = f"actuators/{m.actuator(a).name or a}"
    gain, bias = m.actuator_gainprm[a], m.actuator_biasprm[a]
    gear = float(m.actuator_gear[a][0])
    if m.actuator_gaintype[a] != mujoco.mjtGain.mjGAIN_FIXED or m.actuator_dyntype[a] != mujoco.mjtDyn.mjDYN_NONE:
        rep.refuse(where, "an actuator with dynamics or a non-fixed gain")
        return None
    if m.actuator_biastype[a] == mujoco.mjtBias.mjBIAS_NONE:
        d = {"control": "torque", "gear": _num(gear * gain[0])}
    elif m.actuator_biastype[a] == mujoco.mjtBias.mjBIAS_AFFINE and abs(bias[1]) > 0:
        d = {"control": "position", "gains": {"kp": _num(-bias[1]), "kd": _num(-bias[2])}}
    elif m.actuator_biastype[a] == mujoco.mjtBias.mjBIAS_AFFINE:
        d = {"control": "velocity", "gains": {"kp": _num(gain[0])}}
    else:
        rep.refuse(where, "a muscle actuator")
        return None
    if d["control"] != "torque" and abs(gear - 1) > 1e-12:
        rep.note(where, f"gear {gear} on a servo")
    if m.actuator_ctrllimited[a]:
        d["action_range"] = _vec(m.actuator_ctrlrange[a])
    lo = hi = None
    if m.actuator_forcelimited[a]:
        lo, hi = (float(x) for x in m.actuator_forcerange[a])
    elif m.jnt_actfrclimited[j]:
        lo, hi = (float(x) for x in m.jnt_actfrcrange[j])
    if hi is not None:
        if abs(lo + hi) > 1e-9:
            rep.note(where, f"an uneven force range [{lo}, {hi}]; effort is its larger end")
        d["effort"] = _num(max(abs(lo), abs(hi)))
    return d


def _anchor(m, b: int, jname: dict, rep: _Report) -> Optional[dict]:
    """The root's joints as an anchor, or `None` for a free root."""
    import mujoco

    js = list(range(m.body_jntadr[b], m.body_jntadr[b] + m.body_jntnum[b]))
    if any(m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE for j in js):
        return None
    joints = []
    for j in js:
        jt = _joint(m, j, jname, {}, rep)
        if jt is not None:
            jt["driver"] = "none"
            jt["axis"] = _vec(_rotate(m.body_quat[b], m.jnt_axis[j])) if "axis" in jt else None
            joints.append({k: x for k, x in jt.items() if x is not None})
    out = {"joints": joints}
    f = _frame(m.body_pos[b], m.body_quat[b])
    if f is not None:
        out["frame"] = f
    return out
