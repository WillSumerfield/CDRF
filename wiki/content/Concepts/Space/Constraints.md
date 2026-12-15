---
title: Constraints
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]]; checked on every [[Concepts/Graph/index|graph]].

## Summary
A constraint is a rule a robot must keep that a range alone can't say. A walker knee's length and radius each have
a range, but a knee must also be longer than it is wide:

```json
"constraints": [{"node_type": "Knee", "expr": "length >= 2 * radius",
                 "description": "a knee is longer than it is wide"}]
```

## Details
- An expression constraint is a boolean [[Expressions|expression]].
- A node-count constraint uses `{"kind": "node_count", "types": "@parts", "max": 12}`.
  Omit `types` to count all nodes; optional `min` supplies a lower bound. Roots and sensors receive no special exemptions.
- With `node_type`, it is checked on every node of that type and reads that node's features.
- Without it, it is checked once per graph and reads [[Parameters]], e.g. `scale > 0.6`.
- Imported spaces' constraints apply too.

## Rules
- A graph that breaks any constraint is invalid. `cdrf check` names the node and the constraint.

## Reference
- [[Reference/07 Collision and constraints#9.2 Constraints|§9.2 Constraints]]

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Features]]: ranges are the simpler kind of rule
- [[Expressions]]: what a constraint is written in
