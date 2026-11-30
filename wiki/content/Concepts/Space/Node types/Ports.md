---
title: Ports
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], on a [[Concepts/Space/Node types/index|node type]]. A graph
> [[Edges|edge]] names the ports it uses.

## Summary
A port is a socket on a part: a place, and a direction, where another part plugs in. The walker's knee has two,
`in` at its base and `out` at its tip, so knees stack end to end:

```json
"ports": {"in": {}, "out": {"xyz": ["${length}", 0, 0]}}
```

The torso has two leg sockets, `slot0` and `slot1`.

## Details
- A port is a [[Frames and units|frame]] in the node frame, and may use [[Expressions]].
- The port's frame orients what plugs in: an [[Concepts/Space/Edge types/index|edge type]]'s `mate` and joints are
  written in the parent port's frame.
- Edge types default to joining the parent's `out` to the child's `in`, so most types need only those two names.

## Rules
- Each port carries at most one edge in a graph.
- An edge's ports must exist on its nodes and match its edge type's port patterns.

## Reference
- [[Reference/04 Node types#6.1 Ports **E**|§6.1 Ports]]

## Relates To
- [[Concepts/Space/Node types/index|Node types]]: parent
- [[Concepts/Space/Edge types/index|Edge types]]: what plugs into ports
- [[Chain profile]]: slots `s0 … sN` and out ports
