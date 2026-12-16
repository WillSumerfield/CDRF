---
title: "§9 Collision and constraints"
tags: [leaf]
---
<!-- wiki -->
## Summary
Which shapes collide with which, and the boolean rules every graph must keep.
Plain-words versions: [[Collision]], [[Constraints]].
<!-- /wiki -->
## 9. Collision and constraints

### 9.1 Collision
<!-- wiki -->
What this is → [[Collision]]
<!-- /wiki -->

```json
"collision": {"groups": {"palm": {"collides_with": ["world"]}, "finger": {"collides_with": ["world", "finger"]}},
              "exclude": [["Palm", "@phalanx"]]}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `groups` | name → `{"collides_with": [group, …]}` | `{}` | collision groups; the list holds this space's groups, `default` or `world` |
| `exclude` | list of `[pattern, pattern]` | `[]` | pairs of node-type patterns whose nodes never collide |

1. Every collision shape is in one group: the one it names, else `default`, which collides with everything.
2. Two shapes collide when either's group lists the other's (collision is symmetric); `world` means everything
   outside this graph.
3. The two nodes of an edge never collide unless its type says `collide: true`.
4. A converter **may** report a rule its simulator cannot express exactly.

### 9.2 Constraints
<!-- wiki -->
What this is → [[Constraints]]
<!-- /wiki -->

```json
"constraints": [{"expr": "scale > 0.6", "description": "…"}, {"node_type": "Knee", "expr": "length >= 2 * radius"}]
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `expr` **req** | Starlark expression returning bool or structured result | — | must hold |
| `node_type` | node type name | — | checked on every node of that type; absent, once per graph |
| `description` | text | — | documentation |

A graph that breaks a constraint is invalid. Results must be actual bools or the structured
result below; numbers and strings are not accepted through truthiness. `description` supplies
the diagnostic for a false boolean result. Every imported Space's constraints also apply.

```json
"constraints": [
  {"expr": "len(graph.nodes('#motor')) <= 4", "description": "Motor count budget"},
  {"expr": "sum([n.feature('cost') for n in graph.nodes()]) <= budget"},
  {"expr": "graph.is_tree() and graph.depth() <= 4"}
]
```

Starlark string literals may use single quotes inside JSON expressions. There are no special
`node_count` or `tree_depth` declaration forms in CDRF 4.0. Costs, weights, mechanical analysis and
other domain-specific calculations are author-defined features/functions, without built-in policy.

#### Graph queries

| API | Meaning |
| --- | --- |
| `graph.nodes(pattern=None)`, `edges`, `hyperedges` | element selections, using §3.4 selectors |
| `graph.drives(pattern=None)`, `joints` | declared drives and instantiated joints; pattern selects owning nodes; an edge joint matches either endpoint |
| `neighbors(node)`, `degree(node)` | unique adjacent nodes; incident edge-end count, with a self-edge contributing two |
| `components()`, `is_connected()`, `is_acyclic()`, `is_tree()`, `cycle_count()` | attachment topology; cycle count is `edges - nodes + components` |
| `root()`, `parent(node)`, `children(node)`, `ancestors(node)`, `descendants(node, pattern=None)` | rooted relationships |
| `subtree(node, pattern=None)`, `leaves(pattern=None)`, `depth(node=None)` | subtree including its start, rooted terminals, node depth or greatest graph depth |
| `path_nodes(a, b)`, `path_edges(a, b)`, `distance(a, b)` | unique tree path, its edges and its edge count |

Methods in the last four rows are on `graph`. Node arguments accept an element or node ID.
Collections are unique and deterministic in declaration/traversal order. A selector that matches
no declared type is an error; a valid type may have no graph instances. Element selections reuse
type/group/tag ownership and import rules. An omitted selector selects all elements of that kind.

Elements expose `id`, `kind`, qualified `type`, qualified `tags`, `feature(name, default=...)`,
`has_feature(name)`, and `field(path, default=...)`. The latter lazily evaluates a declared scalar
field, such as a drive's `effort`; it does not infer a mass or a world-space pose. Paths traverse
object fields and numeric list indices separated by dots. Missing reads fail unless an explicit
default is supplied. Features remain literal declarations (§3.3).

Edges expose stored `parent` and `child` elements. Joints and drives expose their owning element;
joints expose a `driver` drive or `None`. Joint queries include selected anchor joints and passive
joints. Drives are declarations on installed nodes, independent of how many joints use them.
Hyperedges expose `members()` as a role-to-element dictionary. Element references in diagnostics
contain both kind and ID, avoiding node/edge ID collisions.

General topology tests work on empty, disconnected and cyclic attachment multigraphs. The empty
graph is acyclic and disconnected, and is not a tree. Rooted relationships, depth, leaves and
unique paths require a nonempty connected acyclic attachment graph. They orient away from the
selected root regardless of stored edge direction, with the normal selected/default/anchored/first-node
root fallback. Ancestors and descendants exclude the starting node; node paths include both endpoints.
Hyperedges do not add branches, attachment connections, distance, or cycles. Spatial path lengths
and built-in force analysis are outside this API; sum declared features along paths instead.

#### Structured results

In a declared `.star` module:

```python
load("cdrf", "result", "violation")

def finger_budget(graph, maximum):
    failures = []
    for finger in graph.nodes("#finger"):
        actual = len(graph.subtree(finger, "#motor"))
        if actual > maximum:
            failures.append(violation(
                message="Finger motor budget exceeded",
                elements=[finger],
                values={"actual": actual, "maximum": maximum},
            ))
    return result(violations=failures)
```

A result contains `cdrf_result: true` and a `violations` list. Each violation contains a string
`message`, a list of `{kind, id}` element references, and a JSON object `values`. Unknown element
references and malformed result objects fail validation. An empty violation list succeeds.
Syntax/asset/resource/dependency errors are failures of evaluation, distinct from false constraints.
Python `Problem.details` retains constraint, graph, offending references and measured values;
error details instead identify the failure kind. Error text retains Starlark source locations.

<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Collision]] · [[Constraints]]: in plain words
<!-- /wiki -->
