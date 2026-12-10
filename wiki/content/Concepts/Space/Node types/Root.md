---
title: Root
tags: [leaf]
---
> **Lives in:** both. The [[Concepts/Space/index|space]] marks which node types may be a root; the
> [[Concepts/Graph/index|graph]] names its root node.

## Summary
The root is the part a robot is built out from: its body, with the limbs hanging off it. It is how a robot says
"start here"; the graph is still not a tree, and may loop or have several anchored parts. The walker has no root yet
and relies on its anchor instead. To give it one, mark the `Torso` type and name the node in the graph:

```json
"node_types": {"Torso": {"root": true, …}},
"graphs": {"walker": {"root": "torso", "nodes": {"torso": {"type": "Torso", …}}, …}}
```

## Details
- `root: true` on a node type means its nodes *may* be a root. Such a type can still appear as an ordinary part
  elsewhere.
- `graph.root` names one node, whose type must have `root: true`.
- Tree converters make the root their **base**: the link everything else hangs from. Without one, they take the
  first anchored node, else the first node. See [[Layout]].
- In the [[Chain profile]], the root's ports `s0 … sN` are the slots limbs hang on.

## Rules
- A graph's `root` must name a node whose type has `root: true`.
- `root: false` is left out of the [[Space hash]], so adding the flag to old spaces as `false` changes nothing.

## Reference
- [[Reference/04 Node types|§6 Node types]] (`root`)
- [[Reference/08 Graph|§10 Graph]] (`graph.root`)

## Relates To
- [[Concepts/Space/Node types/index|Node types]]: parent
- [[Anchors]]: how the root is held
- [[Layout]]: the root as base
- [[Chain profile]]: slots on the root
