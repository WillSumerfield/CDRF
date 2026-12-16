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
3. merges each driven joint's missing `axis`, `limit`, `zero_offset` and `dynamics` from its drive, mapping the axis into the joint
   reference frame; composes hinge offsets into the physical zero pose and transforms later joint axes accordingly;
4. computes each body's mass, centre of mass and inertia from its shapes and materials, or takes its `inertial`
   (with [[Mass and inertia|scaling]]);
5. resolves anchors, sites, sensors, collision groups and exclusions.

The result is a `Resolved`: `space` (name, hash), `parameters`, `materials`, `nodes`, `edges`, `hyperedges` (in
graph order), `collision`, and `root`. `r.layout()` gives the [[Layout]].

Resolved `joint.zero_offset` records the inherited or explicit angle. It is already included in `edge.zero`
or `anchor.frame`, and preceding offsets are included in the resolved joint axes. A consumer applying reported
joint motion must not add the offset again. `edge.mate` retains the declared reference mate.

Each resolved node, edge and hyperedge also has `tags`, an immutable `frozenset` inherited from its type.
Imported names are qualified from the root Space (`vendor.motor`); local tags remain `motor`. Tags contain
no leading `#` and are identical in individual and batched resolution.

`search=[dirs]` tells it where to look for a graph's space, or imports, by name and hash.

### Many graphs at once
`cdrf.resolve_many(doc, names)` resolves a batch of a document's graphs together, as a search algorithm needs for a
population. It groups the batch's elements: every node of one type, every edge of one type between two node
groups, every hyperedge of one type and member groups. CDRF 4.0 evaluates each formula in an isolated
scalar Starlark scope per row, then stores numerical results in group arrays. Graph queries retain each
row's own graph; the former expression vectorization is removed.

```python
batch = cdrf.resolve_many(doc, names)   # names: graphs of doc; None for all
batch[3].nodes["l0"].body.mass          # graph names[3] as a Resolved, built on first use
knees = next(g for g in batch.nodes if g.type == "Knee")
knees.rec.ports["out"].p                # (n, 3): the port for every knee in the batch
knees.gidx                              # the graph of each row
```

In a group, a value that is the same for every row stays a plain Python value, exactly what a single resolve
gives. A value that differs is a numpy array whose first axis is the row. `cdrf.resolve(doc, name)` is a batch of one.
A batch checks the same rules as a single resolve, and each problem is headed `graph '<name>':` and points into `/graphs/<name>`.

## Rules
- Resolving refuses an invalid graph; it never half-resolves. A batch with one invalid graph is refused whole.

## Relates To
- [[Pipeline/index|Pipeline]]: parent
- [[Concepts/Graph/index|Graph]]: what is resolved
- [[Layout]]: the next step
