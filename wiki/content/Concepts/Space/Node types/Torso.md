---
title: Torso
tags: [leaf]
---
> **Lives in:** both. The [[Concepts/Space/index|space]] marks which node types may be a torso; the
> [[Concepts/Graph/index|graph]] names its torso node.

## Summary
The torso is the part a robot is built out from: its body, with the limbs hanging off it. CDRF graphs have no root,
so the torso is how a robot says "start here". The walker
has no torso yet and relies on its anchor instead. To give it one, mark the `Torso` type and name the node in
the graph:

```json
"node_types": {"Torso": {"torso": true, …}},
"graphs": {"walker": {"torso": "torso", "nodes": {"torso": {"type": "Torso", …}}, …}}
```

## Details
- `torso: true` on a node type means its nodes *may* be a torso. Such a type can still appear as an ordinary part
  elsewhere.
- `graph.torso` names one node, whose type must have `torso: true`.
- Tree converters make the torso their **base**: the link everything else hangs from. Without one, they take the
  first anchored node, else the first node. See [[Layout]].
- In the [[Chain profile]], the torso's ports `s0 … sN` are the slots limbs hang on.

## Rules
- A graph's `torso` must name a node whose type has `torso: true`.
- `torso: false` is left out of the [[Space hash]], so adding the flag to old spaces as `false` changes nothing.

## Reference
- [[Reference/04 Node types|§6 Node types]] (`torso`)
- [[Reference/08 Graph|§10 Graph]] (`graph.torso`)

## Relates To
- [[Concepts/Space/Node types/index|Node types]]: parent
- [[Anchors]]: how the torso is held
- [[Layout]]: the torso as base
- [[Chain profile]]: slots on the torso
