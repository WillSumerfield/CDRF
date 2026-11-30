---
title: Frames and units
tags: [leaf]
---
> **Lives in:** both, wherever a position or rotation is written.

## Summary
Everything is in SI units (metres, kilograms, seconds, radians), and every position is a **frame**: a place plus a
rotation, written relative to something. The walker's torso has two leg slots, 3 cm either side, each turned a
quarter turn about y:

```json
"slot0": {"xyz": ["${0.03 * scale}", 0, 0], "rpy": [0, "${pi/2}", 0]}
```

## Details
- **Shape.** `{"xyz": [x, y, z], "rpy": [roll, pitch, yaw]}` or `{"xyz": …, "quat": [x, y, z, w]}`. Missing `xyz`
  is zero; missing rotation is none.
- **`rpy`** is URDF's convention: fixed axes, X then Y then Z, so `R = Rz(yaw)·Ry(pitch)·Rx(roll)`.
- **`quat`** is `[x, y, z, w]`, of unit length within 1e-6.
- **Relative to what.** A frame given *in* frame F maps coordinates in the new frame to coordinates in F. Inside a
  node type, everything is in the **node frame**, the node's own origin. An edge type's `mate` is in the parent
  port's frame.
- **Units.** m, kg, s, rad, N, N·m, Pa. Angles are always radians, which is why the walker writes `${pi/2}`.

## Rules
- A quaternion off unit length by more than 1e-6 is refused.
- The space hash keeps a rotation in the form it was written (`rpy` stays `rpy`), so rewriting one changes the
  hash. See [[Space hash]].

## Reference
- [[Reference/01 Terms and files#2. Files|§2 Files]]: frames, units, identifiers

## Relates To
- [[Concepts/index|Concepts]]: parent
- [[Ports]]: the frames edges attach to
- [[Concepts/Space/Edge types/index|Edge types]]: how frames chain into a pose
