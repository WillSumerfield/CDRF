"""Read a URDF robot into a starting CDRF document (SPEC §15).

One node type and node per link, one edge type and edge per joint, so the graph is the robot. A joint with a ROS
`<transmission>` is driven (a `torque` drive, its `mechanicalReduction` the gear); one without is passive. A
`<mimic>` is a coupling. Gazebo's per-link `mu1` and `kp`/`kd` become the link's contact numbers.
"""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, Union

from ..files import ValidationError, read
from ..model import CDRF, VERSION


def _name(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]", "_", s)
    return s if re.match(r"[A-Za-z_]", s) else f"_{s}"


def _nums(text: Optional[str], n: int, default: float = 0.0) -> list:
    return [float(x) for x in text.split()] if text else [default] * n


def _frame(el: Optional[ET.Element]) -> Optional[dict]:
    """An `<origin>` as a CDRF frame, or `None` for the identity."""
    if el is None:
        return None
    f = {}
    xyz, rpy = _nums(el.get("xyz"), 3), _nums(el.get("rpy"), 3)
    if any(xyz):
        f["xyz"] = xyz
    if any(rpy):
        f["rpy"] = rpy
    return f or None


class _Report:
    def __init__(self):
        self.entries: list[dict] = []
        self.refusals: list[str] = []

    def note(self, where: str, what: str):
        self.entries.append({"where": where, "what": what, "how": "dropped"})

    def refuse(self, where: str, what: str):
        self.refusals.append(f"{where}: {what}")


def read_urdf(source: Union[str, Path], name: Optional[str] = None) -> tuple[CDRF, list]:
    """Read a URDF robot into a CDRF document whose graph is that robot.

    - `source`: a `.urdf` file. Mesh paths are kept relative to it.
    - `name`: the space's name; `import/<robot name>` when `None`.

    Returns `(document, report)`, the report listing what URDF holds that CDRF doesn't. Raises `ValidationError`
    for what has no CDRF form: a floating or planar joint, a `package://` mesh, a link with two parents.
    """
    path = Path(source)
    root_el = ET.parse(path).getroot()
    rep = _Report()
    links = {l.get("name"): l for l in root_el.findall("link")}
    joints = root_el.findall("joint")
    gear = {}
    for t in root_el.findall("transmission"):
        j = t.find("joint")
        red = t.find("actuator/mechanicalReduction")
        red = t.find("mechanicalReduction") if red is None else red  # an Element without children is falsy
        if j is not None:
            gear[j.get("name")] = float(red.text) if red is not None and red.text else 1.0
    gazebo = {g.get("reference"): g for g in root_el.findall("gazebo") if g.get("reference")}
    parent_of = {}
    for j in joints:
        c = j.find("child").get("link")
        if c in parent_of:
            rep.refuse(f"links/{c}", "a link with two parent joints")
        parent_of[c] = j
    roots = [l for l in links if l not in parent_of]
    if len(roots) != 1:
        rep.refuse("robot", f"{len(roots)} root links; one robot has one")
        raise ValidationError(rep.refusals)
    root = roots[0]
    anchor = None
    if root == "world" and not len(links["world"]):  # anchored: the world's joint holds the base
        base_joint = next(j for j in joints if j.find("parent").get("link") == "world")
        base = base_joint.find("child").get("link")
        anchor = {"joints": [x for x in [_joint(base_joint, rep, anchor=True)] if x]}
        if (f := _frame(base_joint.find("origin"))) is not None:
            anchor["frame"] = f
        if base_joint.get("type") == "fixed":
            anchor["joints"] = []
        del links["world"]
        joints = [j for j in joints if j is not base_joint]
        root = base

    assets, materials = {}, {}
    node_types, edge_types, nodes, edges, hyperedge_types, hyperedges = {}, {}, {}, {}, {}, {}
    children = {}
    for j in joints:
        children.setdefault(j.find("parent").get("link"), []).append(j)
    colors = {m.get("name"): m.find("color").get("rgba") for m in root_el.findall("material")
              if m.find("color") is not None}

    for ln, el in links.items():
        n = _name(ln)
        nt = {"ports": {}}
        if ln != root:
            nt["ports"]["in"] = {}
        for j in children.get(ln, []):
            nt["ports"][f"j_{_name(j.get('name'))}"] = _frame(j.find("origin")) or {}
        body = {}
        coll = [s for s in (_shape(c, path, assets, rep, f"links/{ln}/collision") for c in el.findall("collision"))
                if s is not None]
        gz = gazebo.get(ln)
        if gz is not None and coll:
            mu, kp, kd = (gz.findtext(k) for k in ("mu1", "kp", "kd"))
            for s in coll:
                if mu is not None:
                    s["friction"] = {"static": float(mu), "dynamic": float(mu)}
                if kp is not None and kd is not None:
                    s["contact"] = {"stiffness": float(kp), "damping": float(kd)}
            if gz.findtext("selfCollide") is not None:
                rep.note(f"gazebo/{ln}", "selfCollide")
        if coll:
            body["collision"] = coll
        vis = []
        for v in el.findall("visual"):
            s = _shape(v, path, assets, rep, f"links/{ln}/visual")
            if s is None:
                continue
            m = v.find("material")
            rgba = None if m is None else (m.find("color").get("rgba") if m.find("color") is not None
                                           else colors.get(m.get("name")))
            if rgba:
                s["color"] = _nums(rgba, 4)
            vis.append(s)
        if vis:
            body["visual"] = vis
        inert = el.find("inertial")
        if inert is not None or coll:
            body["inertial"] = _inertial(inert)
        if body:
            nt["body"] = body
        if ln == root:
            nt["root"] = True
            if anchor is not None:
                nt["features"] = {"anchor": {"type": "anchor", "default": "source", "values": {"source": anchor}}}
            else:
                rep.note(f"links/{ln}", "the root: a floating base (a URDF loader may fix it)")
        if ln in parent_of:
            j = parent_of[ln]
            jn = j.get("name")
            if jn in gear and j.get("type") != "fixed":
                lim = j.find("limit")
                d = {"control": "torque", "gear": gear[jn]}
                if lim is not None and lim.get("effort") is not None:
                    d["effort"] = float(lim.get("effort"))
                if lim is not None and lim.get("velocity") is not None:
                    d["velocity"] = float(lim.get("velocity"))
                nt["drives"] = {"main": d}
        node_types[n] = nt
        nodes[n] = {"type": n}

    for j in joints:
        p, c, jn = _name(j.find("parent").get("link")), _name(j.find("child").get("link")), j.get("name")
        jt = _joint(j, rep, driven=jn in gear)
        edge_types[c] = {"child_port": "in", "parent": p, "parent_port": f"j_{_name(jn)}", "child": c, "joints": [jt] if jt else []}
        edges[c] = {"child_port": "in", "type": c, "parent": p, "child": c, "parent_port": f"j_{_name(jn)}"}
        mim = j.find("mimic")
        if mim is not None:
            lead = next(x for x in joints if x.get("name") == mim.get("joint"))
            h = f"mimic_{_name(jn)}"
            hyperedge_types[h] = {"kind": "coupling",
                                  "members": {"a": {"edge": _name(lead.find("child").get("link"))},
                                              "b": {"edge": c}},
                                  "joints": [{"member": "a", "index": 0}, {"member": "b", "index": 0}],
                                  "ratio": float(mim.get("multiplier", 1)), "offset": float(mim.get("offset", 0))}
            hyperedges[h] = {"type": h, "members": {"a": _name(lead.find("child").get("link")), "b": c}}
    for tag in ("gazebo",):
        for g in root_el.findall(tag):
            if g.get("reference") is None:
                rep.note(tag, "robot-wide Gazebo settings")
    if rep.refusals:
        raise ValidationError(rep.refusals)

    space = {"name": name or f"import/{_name(root_el.get('name') or 'robot')}"}
    if materials:
        space["materials"] = materials
    space["node_types"] = node_types
    space["edge_types"] = edge_types
    if hyperedge_types:
        space["hyperedge_types"] = hyperedge_types
    if assets:
        space["assets"] = assets
    from ..hashing import space_hash
    doc = {"cdrf": VERSION, "space": space}
    h = space_hash(read(doc).space)
    g = {"space": {"name": space["name"], "hash": h}, "nodes": nodes, "edges": edges}
    if hyperedges:
        g["hyperedges"] = hyperedges
    doc["graphs"] = {"robot": g}
    from ..files import read as read_doc
    d = read_doc(doc)
    return CDRF(d.cdrf, d.meta, d.space, d.graphs, path.parent), rep.entries


def _inertial(el: Optional[ET.Element]) -> dict:
    """A link's `<inertial>` as a body inertial (rotated into the link's axes); none is a massless point."""
    if el is None:
        return {"mass": 0.0}
    mass = float(el.find("mass").get("value"))
    i = el.find("inertia")
    I = [[float(i.get("ixx", 0)), float(i.get("ixy", 0)), float(i.get("ixz", 0))],
         [float(i.get("ixy", 0)), float(i.get("iyy", 0)), float(i.get("iyz", 0))],
         [float(i.get("ixz", 0)), float(i.get("iyz", 0)), float(i.get("izz", 0))]] if i is not None else [[0.0] * 3] * 3
    o = el.find("origin")
    xyz, rpy = (_nums(o.get("xyz"), 3), _nums(o.get("rpy"), 3)) if o is not None else ([0.0] * 3, [0.0] * 3)
    if any(rpy):
        from ..frames import matmul, rpy_matrix, transpose
        R = rpy_matrix(*rpy)
        I = matmul(matmul(R, I), transpose(R))
    return {"mass": mass, "com": xyz, "inertia": {"ixx": I[0][0], "iyy": I[1][1], "izz": I[2][2],
                                                   "ixy": I[0][1], "ixz": I[0][2], "iyz": I[1][2]}}


def _shape(el: ET.Element, path: Path, assets: dict, rep: _Report, where: str) -> Optional[dict]:
    g = el.find("geometry")
    s = {}
    if (f := _frame(el.find("origin"))) is not None:
        s["frame"] = f
    box, cyl, sph, mesh = (g.find(k) for k in ("box", "cylinder", "sphere", "mesh"))
    if box is not None:
        s["box"] = {"size": _nums(box.get("size"), 3)}
    elif cyl is not None:
        s["cylinder"] = {"radius": float(cyl.get("radius")), "length": float(cyl.get("length"))}
    elif sph is not None:
        s["sphere"] = {"radius": float(sph.get("radius"))}
    elif mesh is not None:
        fn = mesh.get("filename")
        if "://" in fn:
            rep.refuse(where, f"mesh {fn!r}: a package or URL path; copy it beside the file")
            return None
        if mesh.get("scale") and any(x != 1.0 for x in _nums(mesh.get("scale"), 3)):
            rep.note(where, "a mesh scale")
        from ..resolve import sha256_file
        assets[fn] = f"sha256:{sha256_file(path.parent / fn)}"
        s["mesh"] = {"path": fn}
    else:
        rep.refuse(where, "a geometry URDF doesn't define")
        return None
    return s


def _joint(j: ET.Element, rep: _Report, driven: bool = False, anchor: bool = False) -> Optional[dict]:
    t = j.get("type")
    where = f"joints/{j.get('name')}"
    if t == "fixed":
        return None
    if t in ("floating", "planar"):
        rep.refuse(where, f"a {t} joint")
        return None
    out = {"type": {"revolute": "revolute", "continuous": "continuous", "prismatic": "prismatic"}[t],
           "driver": "child" if driven and not anchor else "none",
           "axis": _nums(j.find("axis").get("xyz") if j.find("axis") is not None else None, 3) or [1.0, 0.0, 0.0]}
    if not any(out["axis"]):
        out["axis"] = [1.0, 0.0, 0.0]
    n = math.sqrt(sum(c * c for c in out["axis"]))
    out["axis"] = [c / n for c in out["axis"]]
    lim = j.find("limit")
    if lim is not None and t != "continuous":
        out["limit"] = [float(lim.get("lower", 0)), float(lim.get("upper", 0))]
    elif t == "revolute":
        rep.refuse(where, "a revolute joint with no limit")
    if not driven and lim is not None and (lim.get("effort") or lim.get("velocity")):
        rep.note(where, "effort and velocity of a joint no transmission drives")
    dyn = j.find("dynamics")
    if dyn is not None:
        d = {k: float(dyn.get(k)) for k in ("damping", "friction") if dyn.get(k) and float(dyn.get(k))}
        if d:
            out["dynamics"] = d
    if j.find("safety_controller") is not None or j.find("calibration") is not None:
        rep.note(where, "safety controller or calibration")
    return out
