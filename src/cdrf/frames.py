"""Rigid transforms (SPEC §2 frames). Plain 3x3 lists; small and exact enough for files, not for hot loops."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

Mat = list[list[float]]
Vec = tuple[float, float, float]
I3: Mat = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def rpy_matrix(r: float, p: float, y: float) -> Mat:
    """Rotation for fixed-axis roll `r`, pitch `p`, yaw `y` (URDF: `Rz(y) Ry(p) Rx(r)`)."""
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return [[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
            [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
            [-sp, cp * sr, cp * cr]]


def quat_matrix(x: float, y: float, z: float, w: float) -> Mat:
    """Rotation for unit quaternion `x y z w`."""
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def matmul(a: Mat, b: Mat) -> Mat:
    (b00, b01, b02), (b10, b11, b12), (b20, b21, b22) = b
    return [[r0 * b00 + r1 * b10 + r2 * b20, r0 * b01 + r1 * b11 + r2 * b21, r0 * b02 + r1 * b12 + r2 * b22]
            for r0, r1, r2 in a]


def transpose(a: Mat) -> Mat:
    return [list(r) for r in zip(*a)]


def mat_vec(a: Mat, x) -> Vec:
    x0, x1, x2 = x
    (a00, a01, a02), (a10, a11, a12), (a20, a21, a22) = a
    return (a00 * x0 + a01 * x1 + a02 * x2, a10 * x0 + a11 * x1 + a12 * x2, a20 * x0 + a21 * x1 + a22 * x2)


def quat_of(R: Mat) -> tuple[float, float, float, float]:
    """`(x, y, z, w)` of rotation `R`, `w >= 0`."""
    t = R[0][0] + R[1][1] + R[2][2]
    if t > 0:
        s = 2 * math.sqrt(t + 1)
        q = ((R[2][1] - R[1][2]) / s, (R[0][2] - R[2][0]) / s, (R[1][0] - R[0][1]) / s, s / 4)
    elif R[0][0] > R[1][1] and R[0][0] > R[2][2]:
        s = 2 * math.sqrt(1 + R[0][0] - R[1][1] - R[2][2])
        q = (s / 4, (R[0][1] + R[1][0]) / s, (R[0][2] + R[2][0]) / s, (R[2][1] - R[1][2]) / s)
    elif R[1][1] > R[2][2]:
        s = 2 * math.sqrt(1 + R[1][1] - R[0][0] - R[2][2])
        q = ((R[0][1] + R[1][0]) / s, s / 4, (R[1][2] + R[2][1]) / s, (R[0][2] - R[2][0]) / s)
    else:
        s = 2 * math.sqrt(1 + R[2][2] - R[0][0] - R[1][1])
        q = ((R[0][2] + R[2][0]) / s, (R[1][2] + R[2][1]) / s, s / 4, (R[1][0] - R[0][1]) / s)
    return q if q[3] >= 0 else tuple(-c for c in q)


def rpy_of(R: Mat) -> Vec:
    """Fixed-axis `(roll, pitch, yaw)` of rotation `R`."""
    p = math.asin(max(-1.0, min(1.0, -R[2][0])))
    if abs(R[2][0]) < 1 - 1e-12:
        return math.atan2(R[2][1], R[2][2]), p, math.atan2(R[1][0], R[0][0])
    return 0.0, p, math.atan2(-R[0][1], R[1][1])


@dataclass(frozen=True)
class Tf:
    """A rigid transform: a point `x` in the child frame is `R @ x + p` in the parent frame."""
    R: Mat = field(default_factory=lambda: [r[:] for r in I3])
    p: Vec = (0.0, 0.0, 0.0)

    def __mul__(self, o: "Tf") -> "Tf":
        return Tf(matmul(self.R, o.R), self.apply(o.p))

    def apply(self, x) -> Vec:
        (r0, r1, r2), (p0, p1, p2) = mat_vec(self.R, x), self.p
        return (r0 + p0, r1 + p1, r2 + p2)

    def rotate(self, x) -> Vec:
        return mat_vec(self.R, x)

    def inverse(self) -> "Tf":
        Rt = transpose(self.R)
        c0, c1, c2 = mat_vec(Rt, self.p)
        return Tf(Rt, (-c0, -c1, -c2))

    @property
    def quat(self) -> tuple[float, float, float, float]:
        return quat_of(self.R)

    @property
    def rpy(self) -> Vec:
        return rpy_of(self.R)

    def close(self, o: "Tf", tol: float = 1e-9) -> bool:
        return all(abs(a - b) <= tol for ra, rb in zip(self.R, o.R) for a, b in zip(ra, rb)) and \
            all(abs(a - b) <= tol for a, b in zip(self.p, o.p))
