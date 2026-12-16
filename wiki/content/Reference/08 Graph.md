---
title: "§10 Graph"
tags: [leaf]
---
<!-- wiki -->
## Summary
The graph object (one robot, held by name in a file's `graphs`) and every rule a valid graph and space keep.
Plain-words version: [[Concepts/Graph/index|Graph]].
<!-- /wiki -->
## 10. Graph
<!-- wiki -->
What this is → [[Concepts/Graph/index|Graph]]
<!-- /wiki -->

```json
"graphs": {"<name>": {"space": {"name": "…", "hash": "sha256:…", "path": "…"}, "parameters": {…}, "shared": {…},
                      "nodes": {…}, "edges": {…}, "hyperedges": {…}}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `space.name` **req** | string | — | identifies the space, with `hash` |
| `space.hash` **req** | `sha256:…` (§12) | — | the space's hash |
| `space.path` | relative path | — | optionally locates it |
| `root` | node id | unique node of `space.default_root`, if declared | the node the robot is built out from; its type **must** have `root: true` |
| `parameters` | name → value | each `default` | free parameter values |
| `shared` | `{type: {feature: value}}` | each `default` | values of `shared` features of node, edge or hyperedge types |
| `nodes` | id → node | `{}` | below |
| `edges` | id → edge | `{}` | below |
| `hyperedges` | id → hyperedge | `{}` | below |

If the file also has a `space`, that is the one, and every graph's name and hash **must** match it.

An explicit `root` takes precedence. Otherwise, when the space declares `default_root`, exactly one existing
node must have that type; zero or multiple matches require an explicit `root`. No node is created. The default
type must exist and have `root: true`. Without a default, layout uses the first anchored node, else the first node.

**Node:**

| Field | Value | Default | Meaning |
|---|---|---|---|
| `type` **req** | node type name | — | the kind of part |
| `features` | name → value | each `default` | free feature values |
| `merge_rigid` | boolean | `settings.merge_rigid_default`, else `true` | allow this node to merge into its layout parent's output body across a rigid edge (§11.2) |

**Edge:**

| Field | Value | Default | Meaning |
|---|---|---|---|
| `type` **req** | edge type name | — | the permission it uses |
| `parent`, `child` **req** | node ids | — | the two nodes joined |
| `parent_port`, `child_port` **req** | port ids | — | where on them |
| `features` | name → value | each `default` | free feature values |
| `initial` | one entry per joint; `null` keeps the type's | the type's | start positions |

**Hyperedge:**

| Field | Value | Default | Meaning |
|---|---|---|---|
| `type` **req** | hyperedge type name | — | what it is one of |
| `members` **req** | role → node or edge id | — | who plays each role; every role of the type |
| `features` | name → value | each `default` | free feature values |

A feature value is resolved, in order, from the element in the graph (or `graph.shared` for a shared feature), then
the declaration's `default`; a fixed feature always has its `value`.

### 10.1 Validity
<!-- wiki -->
What this is → [[Concepts/Graph/index|Graph]], [[Python API]] (`cdrf.validate`)
<!-- /wiki -->

A graph is valid when all of these hold; a reader **must** report every failure, not only the first. It
**may** stop early at a file that breaks the schema or a space that is invalid, since the rest can't be judged:

1. its space is found and its hash matches;
2. every type it names exists;
3. every value is in its domain, no fixed feature is set, `nodes.*.features` sets no shared feature, and every
   constraint holds;
4. every edge: its nodes exist, its ports exist on them, and its type's `parent`, `child`, both port patterns and
   `where` match, and `initial`, if given, has one entry per joint;
5. no port carries more than one edge;
6. every hyperedge: its members exist and match their roles, and every site, joint index and drive it names exists, and
   couplings, tendons and slider-cranks follow §8's rules;
7. every expression evaluates to the kind of value its field needs;
8. every drive a joint names exists on its driver;
9. its `root`, if given, names a node whose type has `root: true`.

A space is valid when graph-independent expressions type-check at defaults (§3.2), every declaration
pattern matches something, referenced materials/assets/groups/drives exist, module pins and source validate,
and imports resolve. Graph-dependent expressions and selectors are checked against complete candidates.

Branches, cycles and disconnected graphs are valid. A converter **may** refuse what its simulator cannot build (§11).
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Concepts/Graph/index|Graph]] · [[Nodes]] · [[Edges]] · [[Hyperedges]] · [[Feature values]]: in plain words
<!-- /wiki -->
