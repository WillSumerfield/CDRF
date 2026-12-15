---
title: Layout
tags: [leaf]
---
## Summary
A CDRF graph may omit its root and may loop, but the VSim, MJCF and URDF converters all write a tree: one base link, everything hanging
off it. Layout picks the base and walks out from it. For the walker the base is the torso, because it is
the first anchored node, and the tree runs from it through its knees down to the feet.

## Details
1. **Base.** The explicit graph [[Root]] or the unique node selected by `space.default_root`, else the first anchored node in `nodes` order, else the first node.
2. **Spanning tree.** Breadth-first from the base, taking edges in `edges` order and in either direction. An edge
   entered from its child end is **inverted**: the child becomes the tree parent.
3. **Cycles.** An edge left over closes a loop. Layout only lists it (`cycles`); all three converters refuse it today,
   naming the edge. MJCF could close it with an equality constraint, which isn't built yet.
4. **Pieces.** A disconnected graph lays out one tree per piece, each with its own base. All three converters refuse
   more than one piece today.
5. **Pose.** Each node's frame in its base's frame with every joint at 0.

The choice of base doesn't change the physics, only how the file is written. It can change whether the graph
converts: today's converters refuse an edge with joints entered from its child, so prefer a base the edges point
away from.

```python
lay = r.layout()
lay.base, lay.order, lay.tree["l0"], lay.cycles, lay.pose["f0"]
```

## Reference
- [[Reference/09 Converters#11.2 Trees and cycles|§11.2 Trees and cycles]]

## Relates To
- [[Pipeline/index|Pipeline]]: parent
- [[Root]]: the preferred base
- [[Anchors]]: the fallback base
