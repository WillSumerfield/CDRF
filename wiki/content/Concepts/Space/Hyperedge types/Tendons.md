---
title: Tendons
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], a kind of
> [[Concepts/Space/Hyperedge types/index|hyperedge type]].

## Summary
A tendon is a cord: pull it and joints move. The gripper's flexor runs from the palm, over a pulley on the proximal
phalanx, to the fingertip, and a position-controlled motor pulls it:

```json
"flexor": {"kind": "spatial_tendon",
           "members": {"base": {"node": "Palm"}, "mid": {"node": "Proximal"}, "tip": {"node": "Distal"}},
           "route": [{"site": "base.anchor0"}, {"wrap": "mid.pulley"}, {"site": "tip.insertion"}],
           "rest_length": 0.07, "stiffness": 200, "damping": 1, "limit": [0.04, 0.09],
           "drive": {"control": "position", "gains": {"kp": 50, "kd": 1}, "effort": 20}}
```

## Details
- **Fixed tendon.** Its length is a weighted sum of joint positions, `L = Σ coefₖ·qₖ`; `joints` lists each with its
  `coef`. No geometry.
- **Spatial tendon.** A cord through `{"site": …}` points in order, wrapping around `{"wrap": …}` sites (a sphere or
  cylinder on a [[Sites|site]]). `L` is its actual length.
- **Both** take `rest_length`, `stiffness` and `damping` (a spring about the rest length), `limit` on `L`, and an
  optional `drive` acting on `L`.
- **Cords only pull.** A spatial tendon's spring acts only while the cord is longer than `rest_length`, and its drive
  never pushes. So it can't slow down what it pulls: that takes friction, another tendon or a spring. A fixed tendon
  acts both ways.
- **Which way is pulling?** Positive force makes a tendon longer, so pulling is negative. A `torque` drive on a cord
  needs a negative `gear·u` to do anything: with `"gear": -2`, an action of 1 pulls with 2 N. A `position` drive pulls
  when its target is shorter than the cord. A `velocity` drive pulls when its target is below `L`'s speed, which is
  negative while the cord shortens.

## Rules
- A spatial tendon whose `stiffness` isn't 0 needs a `rest_length`; a fixed tendon's is 0 when unset.
- Each wrap needs a site just before it and one just after.

## In simulators
| | VSim | MJCF | URDF |
|---|---|---|---|
| fixed tendon | reported | `<fixed>` | reported |
| spatial tendon | reported | `<spatial>` | reported |
| its drive | reported with it | an actuator named after the tendon | reported with it |

- **MJCF damping** acts even while a cord is slack, so a slack cord still resists moving, in both directions.
- **MJCF limits** hold `L` from both sides, so a lower limit can push a cord longer.
- **MJCF wraps** don't collide or add mass. MuJoCo ignores a wrap cylinder's length, so the cord wraps as if it had
  no ends; the length is reported as dropped.
- **MJCF effort** caps the drive's force after `gear`, as on any drive. MuJoCo's `forcerange` comes before `gear`, so
  the converter divides a `torque` drive's limits by its `gear`.
- **MJCF stability.** Strong drive gains, damping or stiffness can be unstable on light parts: see [[Drives]].
- **VSim** has tendons only through its API, which the [[Sidecar]]'s `applied` is meant to carry.

## Reference
- [[Reference/06 Hyperedge types|§8 Hyperedge types]]
- [[Reference/09 Converters#11.6 MJCF|§11.6 MJCF]]

## Relates To
- [[Concepts/Space/Hyperedge types/index|Hyperedge types]]: parent
- [[Sites]]: routes and wraps
- [[Drives]]: a tendon's actuator
