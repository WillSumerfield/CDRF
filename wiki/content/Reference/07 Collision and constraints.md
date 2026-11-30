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
| `expr` **req** | boolean expression | — | must hold |
| `node_type` | node type name | — | checked on every node of that type; absent, once per graph |
| `description` | text | — | documentation |

A graph that breaks a constraint is invalid.
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Collision]] · [[Constraints]]: in plain words
<!-- /wiki -->
