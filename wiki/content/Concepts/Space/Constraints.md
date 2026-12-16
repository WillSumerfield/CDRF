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
- Every constraint is a Starlark [[Expressions|expression]], returning an actual bool or detailed violations.
- Count components with `len(graph.nodes("@parts")) <= 12`; sum custom cost or weight features with
  `sum([n.feature("cost") for n in graph.nodes()]) <= budget`. There are no built-in domain budgets.
- Use subtree/path queries, topology tests, comparisons and normal conditions for more nuanced rules.
- Reuse calculations through pinned `.star` functions and named measurements.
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
