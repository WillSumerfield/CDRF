---
title: Nodes
tags: [leaf]
---
> **Lives in:** the [[Concepts/Graph/index|graph]]. Its type lives in the space.

## Summary
A node is one part in a robot: this knee, that foot. It names its [[Concepts/Space/Node types/index|node type]] and
sets that type's free features:

```json
"l0": {"type": "Knee", "features": {"length": 0.05}},
"f1": {"type": "Foot/Ball", "features": {"pattern": "spotted"}}
```

## Details
- The id (`l0`) names the node downstream: its link is `l0`, unless a rigid edge merges it into its parent's link.
  The [[Output names|converter's result]] says which link each node is in.
- `features` sets free features; any not set take their default. A shared feature is set in `graph.shared`
  instead.
- An anchored type's node picks its anchor here: `"features": {"anchor": "planar"}`.

## Rules
- The type must exist; every value must be in its domain; no fixed or shared feature may be set here.
- Ids use `[A-Za-z0-9_.-]`.

## Reference
- [[Reference/08 Graph|§10 Graph]]

## Relates To
- [[Concepts/Graph/index|Graph]]: parent
- [[Concepts/Space/Node types/index|Node types]]: what a node is one of
- [[Feature values]]: how unset values are found
