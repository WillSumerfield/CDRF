"""Mass properties: uniform solids (SPEC §6.3 "Mass") and the inertia scaling rules (§6.3.1)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .frames import Mat, Tf, Vec, matmul, transpose


@dataclass(frozen=True)
class MassProps:
    """Mass `mass` kg, centre of mass `com` and inertia `inertia` about `com`, both in one frame's axes."""
    mass: float
    com: Vec
    inertia: Mat


def tensor(ixx: float, iyy: float, izz: float, ixy: float = 0.0, ixz: float = 0.0, iyz: float = 0.0) -> Mat:
    """The symmetric inertia matrix from its six entries."""
    return [[ixx, ixy, ixz], [ixy, iyy, iyz], [ixz, iyz, izz]]


def entries(i: Mat) -> dict[str, float]:
    """`{"ixx": …, …}` from a symmetric matrix."""
    return {"ixx": i[0][0], "iyy": i[1][1], "izz": i[2][2], "ixy": i[0][1], "ixz": i[0][2], "iyz": i[1][2]}


def primitive(kind: str, dims: dict, density: float) -> MassProps:
    """A uniform solid in its own frame (centred; cylinder and capsule axes along z).

    - `kind`: `box`, `sphere`, `cylinder`, `capsule` or `ellipsoid`.
    - `dims`: `size`, `radius`, `length` or `radii` as in SPEC §6.3.
    - `density`: kg/m³.
    """
    z = (0.0, 0.0, 0.0)
    if kind == "box":
        x, y, h = dims["size"]
        m = density * x * y * h
        return MassProps(m, z, tensor(m * (y * y + h * h) / 12, m * (x * x + h * h) / 12, m * (x * x + y * y) / 12))
    if kind == "sphere":
        r = dims["radius"]
        m = density * 4 / 3 * math.pi * r ** 3
        return MassProps(m, z, tensor(*(0.4 * m * r * r,) * 3))
    if kind == "ellipsoid":
        a, b, c = dims["radii"]
        m = density * 4 / 3 * math.pi * a * b * c
        return MassProps(m, z, tensor(m * (b * b + c * c) / 5, m * (a * a + c * c) / 5, m * (a * a + b * b) / 5))
    r, h = dims["radius"], dims["length"]
    mc = density * math.pi * r * r * h
    if kind == "cylinder":
        side = mc * (3 * r * r + h * h) / 12
        return MassProps(mc, z, tensor(side, side, mc * r * r / 2))
    if kind != "capsule":
        raise ValueError(f"no solid formula for {kind!r}")
    ms = density * 4 / 3 * math.pi * r ** 3  # the two caps make one sphere
    # each hemisphere's COM is 3r/8 from its flat face; the flat face sits h/2 from the centre
    cap_side = ms * (0.4 * r * r) / 2 * 2 - ms * (3 * r / 8) ** 2 + ms * (h / 2 + 3 * r / 8) ** 2
    side = mc * (3 * r * r + h * h) / 12 + cap_side
    return MassProps(mc + ms, z, tensor(side, side, mc * r * r / 2 + 0.4 * ms * r * r))


@lru_cache(maxsize=256)
def _mesh(path: str):
    import trimesh
    return trimesh.load_mesh(path, force="mesh")


def mesh(path: Path, convex: str, transform: Tf, scale: Vec, density: float) -> MassProps:
    """A uniform solid mesh, in the node frame.

    - `path`: the mesh file.
    - `convex`: `hull` uses the convex hull; `decompose` and `exact` the mesh itself, which must be watertight.
    - `transform`: the shape frame in the node frame.
    - `scale`: the body's per-axis scale, applied after `transform` (about the node origin, node axes).
    - `density`: kg/m³.

    Raises `ValueError` for a mesh that isn't watertight where it must be.
    """
    import numpy as np
    m = _mesh(str(path)).copy()
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = np.asarray(transform.R), transform.p
    m.apply_transform(np.diag([*scale, 1.0]) @ T)
    if convex == "hull":
        m = m.convex_hull
    elif not m.is_watertight:
        raise ValueError(f"{path.name}: not watertight, so its volume is undefined (use convex: hull or an inertial)")
    m.density = density
    return MassProps(float(m.mass), tuple(float(c) for c in m.center_mass),
                     [[float(c) for c in r] for r in m.moment_inertia])


def transformed(mp: MassProps, tf: Tf) -> MassProps:
    """`mp` given in a frame `tf` maps into the parent frame."""
    return MassProps(mp.mass, tf.apply(mp.com), matmul(matmul(tf.R, mp.inertia), transpose(tf.R)))


def combine(parts: list[MassProps]) -> MassProps:
    """The sum of several bodies in one frame, inertia about the combined COM (parallel axis)."""
    m = sum(p.mass for p in parts)
    com = tuple(sum(p.mass * p.com[i] for p in parts) / m for i in range(3))
    out = [[0.0] * 3 for _ in range(3)]
    for p in parts:
        d = [p.com[i] - com[i] for i in range(3)]
        dd = sum(c * c for c in d)
        for r in range(3):
            for c in range(3):
                out[r][c] += p.inertia[r][c] + p.mass * ((dd if r == c else 0.0) - d[r] * d[c])
    return MassProps(m, com, out)


def scale_inertial(rule: str, mp: MassProps, scale: Vec) -> MassProps:
    """Apply a SPEC §6.3.1 scaling rule to an explicit inertial given at scale 1 in node axes."""
    if rule == "none":
        return mp
    tr = mp.inertia[0][0] + mp.inertia[1][1] + mp.inertia[2][2]
    second = [[(0.5 * tr if r == c else 0.0) - mp.inertia[r][c] for c in range(3)] for r in range(3)]
    k = scale[0] * scale[1] * scale[2] if rule == "uniform-density" else 1.0
    s2 = [[k * scale[r] * second[r][c] * scale[c] for c in range(3)] for r in range(3)]
    tr2 = s2[0][0] + s2[1][1] + s2[2][2]
    return MassProps(k * mp.mass, tuple(s * c for s, c in zip(scale, mp.com)),
                     [[(tr2 if r == c else 0.0) - s2[r][c] for c in range(3)] for r in range(3)])
