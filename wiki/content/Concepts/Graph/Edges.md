---
title: Edges
tags: [leaf]
---
> **Lives in:** the [[Concepts/Graph/index|graph]]. Its type, the permission, lives in the space.

## Summary
An edge is one join in a robot: this knee hangs off that slot of the torso. It names the
[[Concepts/Space/Edge types/index|edge type]] that allows it, the two nodes, and which ports:

```json
"e0": {"type": "torso_knee", "parent": "torso", "parent_port": "slot0", "child": "l0", "child_port": "in"},
"e3": {"type": "torso_knee", "parent": "torso", "parent_port": "slot1", "child": "r0", "child_port": "in", "initial": [-0.5]}
```

## Details
- `parent_port` and `child_port` are both required; neither is inferred.
- `features` sets the edge type's free features.
- `initial` overrides the start positions of the type's joints, one entry per joint; `null` keeps the type's. Above,
  the right leg starts at −0.5 rad where the type says 0.5.
- Parent and child give the edge a direction, but the graph is not a tree: a converter may enter an edge from either
  end. See [[Layout]].

## Rules
- Its nodes and ports must exist and fit the edge type's patterns and `where`.
- A port carries at most one edge.
- `initial`, if given, has one entry per joint.

## In simulators
The edge's joints are named `<edge>/<k>`. A rigid edge usually merges its child into the
parent's link. Today's converters refuse an edge with joints entered from its child end.

## Reference
- [[Reference/08 Graph|§10 Graph]]

## Relates To
- [[Concepts/Graph/index|Graph]]: parent
- [[Concepts/Space/Edge types/index|Edge types]]: the permission
- [[Joints]]: what `initial` sets
