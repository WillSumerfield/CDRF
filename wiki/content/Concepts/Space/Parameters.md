---
title: Parameters
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]]. A graph sets the free ones in `graph.parameters`.

## Summary
Parameters are [[Features]] of the whole space rather than of one part: a knob any part can read. The
walker's `scale` grows or shrinks its torso; a robot sets it once.

```json
"parameters": {"scale": {"type": "real", "min": 0.5, "max": 2.0, "default": 1.0},
               "feet":  {"type": "group", "value": ["re:^Foot/.*"]}}
```

`feet` is a different kind of parameter: a **group**, a named list of [[Patterns]] used as `@feet`.
Fixed `node_type` and `graph` parameters select one existing part type or one named graph.

## Details
- **Free parameters** take one value per graph, in `graph.parameters`; missing ones take their `default`.
- **Numeric choices** use `values` instead of `min`/`max`, just like other features: for example,
  `{"type": "integer", "values": [2, 4, 8], "default": 4}` permits only those three numbers.
- **Groups** are always fixed. Their `value` is a list of patterns, and `@name` anywhere a pattern goes means all of
  them.
- **Node-type references** use `{"type": "node_type", "value": "Part"}`. The type must exist.
- **Graph references** use `{"type": "graph", "value": "assemblies.example"}`. The graph must exist in the same
  document. A reference selects a graph without copying or instantiating it.
- Both reference types are fixed, cannot be overridden by a graph, and cannot be read in an expression.
- **Read by name.** Any [[Expressions|expression]] in the space can read a parameter by its bare name (`scale`).
- **Imported** parameters are `alias.name`, set in a graph as `"acme.scale"`.

## Rules
- A feature may not shadow an expression-valued parameter of the same full name. Groups and fixed references are not expression values.
- A group may not contain itself, directly or through other groups.

## Reference
- [[Reference/03 Space and parameters#5. Parameters|§5 Parameters]]

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Features]]: parameters are features of the space
- [[Patterns]]: what groups hold
