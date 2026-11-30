---
title: Resolve
tags: [leaf]
---
## Summary
Resolving turns a graph from a description into numbers. Every knee's `${length}` becomes 0.05, every joint learns
its axis from its drive, every part gets a mass. Converters only ever see the resolved form, so none of them has to
understand expressions or the format's defaults. What only a simulator can default stays `None`.

```python
r = cdrf.resolve(cdrf.read("examples/walker.cdrf"))
r.nodes["l0"].body.mass          # kg, from density × capsule volume
r.edges["e0"].joints[0].axis     # (0, 1, 0), from the knee's drive
```

## Details
`cdrf.resolve(doc)`:
1. checks the graph against its space (and the space on its own, unless `check_space=False`) and raises
   `ValidationError` listing every problem it can reach (an invalid space stops it before the graph);
2. works out every [[Feature values|feature value]] and every [[Expressions|expression]];
3. merges each driven joint's missing `axis`, `limit` and `dynamics` from its drive, mapping the axis into the joint
   frame;
4. computes each body's mass, centre of mass and inertia from its shapes and materials, or takes its `inertial`
   (with [[Mass and inertia|scaling]]);
5. resolves anchors, sites, sensors, collision groups and exclusions.

The result is a `Resolved`: `space` (name, hash), `parameters`, `materials`, `nodes`, `edges`, `hyperedges` (in
graph order), `collision`, and `torso`. `r.layout()` gives the [[Layout]].

`search=[dirs]` tells it where to look for a graph's space, or imports, by name and hash.

## Rules
- Resolving refuses an invalid graph; it never half-resolves.

## Relates To
- [[Pipeline/index|Pipeline]]: parent
- [[Concepts/Graph/index|Graph]]: what is resolved
- [[Layout]]: the next step
