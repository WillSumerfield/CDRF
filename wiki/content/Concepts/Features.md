---
title: Features
tags: [leaf]
---
> **Lives in:** both. The [[Concepts/Space/index|space]] declares a feature; the [[Concepts/Graph/index|graph]]
> sets its value.

## Summary
A feature is a knob on a part. The space says what the knob is called, what type it is and which values it accepts; a
robot then turns it. A knee's length is a feature: every knee has one, but each knee in a robot can be a different
length.

In the walker, a knee has two:

```json
"Knee": {"features": {
  "length": {"type": "real", "min": 0.01, "max": 0.08, "default": 0.05, "unit": "m"},
  "radius": {"type": "real", "min": 0.004, "max": 0.01, "default": 0.006, "unit": "m", "shared": true}}}
```

and the walker's graph sets them:

```json
"l0": {"type": "Knee", "features": {"length": 0.05}},
"shared": {"Knee": {"radius": 0.006}}
```

## Details
- **Where they live.** Node types, edge types and hyperedge types each have `features`. The space's own
  [[Parameters]] are features too, for the whole space.
- **Types.** `real`, `integer`, `bool`, `enum`, `string`, `anchor`, and `group` for parameters only.
- **Fixed or free.** A feature with `value` is **fixed**: the same everywhere, and a graph may not set it. A feature
  with `default` is **free**: each robot may set it, and the default is used when it doesn't. Exactly one of the two
  is given.
- **Shared.** A free feature with `shared: true` takes one value per type for the whole robot, set in
  `graph.shared`. The walker's knees all have the same radius, but each its own length.
- **Who reads it.** [[Expressions]] read features by name: the knee's port sits at `${length}`. A feature nothing
  reads is a **user feature**. CDRF checks its domain and passes it through to the converter's [[Sidecar]], so you
  can carry your own data (a part number, a colour name).
- **Simulator features.** A name in a simulator namespace, like `mujoco.solref` or `vsim.stage_mass`, is
  for that simulator's converter only; others ignore it.
- **`anchor`** is the one name CDRF itself gives meaning to: see [[Anchors]].

How a value is found for a given node is on [[Feature values]].

## Rules
- Exactly one of `value` and `default`, and it must be in the domain (`min`/`max`, or one of `values`).
- `real` and `integer` features can use a `values` list instead of `min`/`max`. The list is nonempty and unique;
  one choice is allowed. Only listed numbers are valid, with exact numeric equality and no rounding tolerance.
- Feature values are literals, never expressions.
- A feature may not shadow an expression-valued Space parameter with the same full name. Groups and fixed references are not expression values.
- Only free features can be `shared`.
- A graph may not set a fixed feature, nor set a shared feature per node.

## In simulators
Simulators have no features: by the time a converter runs, every feature has a number and every expression is
worked out (see [[Resolve]]). User features go to the sidecar's `user_features`.

## Reference
- [[Reference/02 Values#3.3 Features|§3.3 Features]]: the field table

## Relates To
- [[Concepts/index|Concepts]]: parent
- [[Feature values]]: how a graph's values are resolved
- [[Parameters]]: features of the whole space
- [[Expressions]]: how features are read
