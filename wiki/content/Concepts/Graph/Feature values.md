---
title: Feature values
tags: [leaf]
---
> **Lives in:** the [[Concepts/Graph/index|graph]].

## Summary
Every feature on every part ends up with one value. The graph sets the ones it cares about, and everything else
falls back to the space's defaults. The walker sets `l0`'s length; `r0` sets none, so it gets the knee's default,
0.05 m.

## Details
A feature's value is, in order:
1. **fixed** in the space: always its `value`;
2. set in the graph: on the element (`nodes.l0.features.length`), or for a shared feature in `graph.shared`;
3. otherwise the declaration's `default`.

Free [[Parameters]] work the same way through `graph.parameters`.

## Rules
- Setting a fixed feature, or a shared feature on one node, is invalid.
- Every value must be in its domain.

## Reference
- [[Reference/08 Graph|§10 Graph]]

## Relates To
- [[Concepts/Graph/index|Graph]]: parent
- [[Features]]: fixed, free and shared
