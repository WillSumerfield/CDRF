"""The space hash (SPEC §12): the canonical form, serialised by RFC 8785, hashed with SHA-256."""
from __future__ import annotations

import copy
import hashlib

import rfc8785

from .model import Space, encode

_DYNAMICS = ("damping", "stiffness", "spring_ref", "friction", "armature")


def _frame(f):
    f = dict(f or {})
    f.setdefault("xyz", [0, 0, 0])
    if "rpy" not in f and "quat" not in f:
        f["quat"] = [0, 0, 0, 1]
    return f


def _dynamics(d):
    d = dict(d or {})
    for k in _DYNAMICS:
        d.setdefault(k, 0)
    return d


def _joint(j):
    if j["driver"] in ("parent", "child", "self"):
        j["driver"] += ".main"
    if j["driver"] == "none":  # a driven joint inherits missing dynamics from its drive, so only `none` fills
        j["dynamics"] = _dynamics(j.get("dynamics"))
        if j.get("zero_offset") == 0:
            j.pop("zero_offset")


def _drive(d):
    if d.get("zero_offset") == 0:
        d.pop("zero_offset")
    d.setdefault("gear", 1)
    d.setdefault("time_constant", 0)
    d.setdefault("transmission", "joint")
    d["dynamics"] = _dynamics(d.get("dynamics"))


def _features(fs):
    for f in (fs or {}).values():
        f.pop("description", None)
        if f["type"] == "anchor":
            for a in f["values"].values():
                if a is not None:
                    a["frame"] = _frame(a.get("frame"))
                    for j in a["joints"]:
                        _joint(j)


def _tags(t):
    if t.get("tags"):
        t["tags"] = sorted(t["tags"])
    else:
        t.pop("tags", None)


def canonical(space: Space) -> dict:
    """The canonical form of `space`: every `description` and import `path` removed, every SPEC §13 default written
    out."""
    s = copy.deepcopy(encode(space, namespaces=False))
    from .starlark_runtime import PROFILE
    s["expression_profile"] = PROFILE
    for module in (s.get("modules") or {}).values():
        module.pop("path", None)
    for ref in (s.get("imports") or {}).values():
        ref.pop("path", None)  # where an import lives is not what it is
    _features(s.get("parameters"))
    for nt in (s.get("node_types") or {}).values():
        _tags(nt)
        nt.pop("description", None)
        if nt.get("root") is False:  # the default; dropped, not written out, so flagless spaces keep their hash
            del nt["root"]
        _features(nt.get("features"))
        if "ports" in nt:
            nt["ports"] = {k: _frame(f) for k, f in nt["ports"].items()}
        for site in (nt.get("sites") or {}).values():
            site.update(_frame({k: site[k] for k in ("xyz", "rpy", "quat") if k in site}))
            if "sensor" in site:
                site["sensor"].setdefault("noise", 0)
        b = nt.get("body")
        if b is not None:
            if "deformable" not in b:
                b.setdefault("scaling", "none")
            for i, sh in enumerate(b.get("collision") or []):
                sh["frame"] = _frame(sh.get("frame"))
                sh.setdefault("group", "default")
            for sh in b.get("visual") or []:
                sh["frame"] = _frame(sh.get("frame"))
            for sh in (b.get("collision") or []) + (b.get("visual") or []):
                if "mesh" in sh:
                    sh["mesh"].setdefault("convex", "hull")
        for d in (nt.get("drives") or {}).values():
            _drive(d)
    for et in (s.get("edge_types") or {}).values():
        _tags(et)
        et.pop("description", None)
        _features(et.get("features"))
        et["mate"] = _frame(et.get("mate"))
        et.setdefault("joints", [])
        for j in et["joints"]:
            _joint(j)
        et.setdefault("collide", False)
    for ht in (s.get("hyperedge_types") or {}).values():
        _tags(ht)
        ht.pop("description", None)
        _features(ht.get("features"))
        if ht["kind"] == "coupling":
            ht.setdefault("offset", 0)
        for j in ht.get("joints") or []:
            j.setdefault("index", 0)
        if "drive" in ht:
            _drive(ht["drive"])
    for c in s.get("constraints") or []:
        c.pop("description", None)
    return s


_HASHES: dict[int, tuple[Space, str]] = {}


def space_hash(space: Space) -> str:
    """`sha256:<hex>` of `space`'s canonical form. Remembered per space object (they are immutable), so
    resolving many graphs of one space hashes it once."""
    hit = _HASHES.get(id(space))
    if hit is not None and hit[0] is space:
        return hit[1]
    h = "sha256:" + hashlib.sha256(rfc8785.dumps(canonical(space))).hexdigest()
    if len(_HASHES) >= 256:
        _HASHES.clear()
    _HASHES[id(space)] = (space, h)
    return h
