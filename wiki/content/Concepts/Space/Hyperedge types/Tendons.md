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

## In simulators
Reported by every converter today. VSim has tendons only through its API, which the [[Sidecar]]'s `applied` is meant
to carry.

## Reference
- [[Reference/06 Hyperedge types|§8 Hyperedge types]]

## Relates To
- [[Concepts/Space/Hyperedge types/index|Hyperedge types]]: parent
- [[Sites]]: routes and wraps
- [[Drives]]: a tendon's actuator
