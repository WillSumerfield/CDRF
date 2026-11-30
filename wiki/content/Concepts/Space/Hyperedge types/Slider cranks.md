---
title: Slider cranks
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], a kind of
> [[Concepts/Space/Hyperedge types/index|hyperedge type]].

## Summary
A slider-crank is a connecting rod, as between a piston and a crankshaft: a linear actuator pushes, and the rod turns
that into rotation. CDRF writes it as a rod of fixed length between two sites, with a drive on the slider. An
illustration (neither example has one):

```json
"piston": {"kind": "slider_crank", "members": {"arm": {"node": "Arm"}, "base": {"node": "Base"}},
           "crank": "arm.pin", "slider": "base.rail", "rod_length": 0.05,
           "drive": {"control": "torque", "gear": 10}}
```

## Details
- `crank` and `slider` are sites (`role.site`); `rod_length` is fixed.
- The drive acts along the slider site's z.

## In simulators
Reported by every converter today; MJCF's slider-crank transmission can hold it.

## Reference
- [[Reference/06 Hyperedge types|§8 Hyperedge types]]

## Relates To
- [[Concepts/Space/Hyperedge types/index|Hyperedge types]]: parent
- [[Sites]]: the rod's ends
