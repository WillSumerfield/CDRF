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

`feet` is a different kind of parameter: a **group**, a named list of [[Patterns]] used as `@feet`. A **tree** is
another: nested lists of node types, such as a starting limb `["Hip", ["Knee", ["Foot"]]]`.

## Details
- **Free parameters** take one value per graph, in `graph.parameters`; missing ones take their `default`.
- **Groups** are always fixed. Their `value` is a list of patterns, and `@name` anywhere a pattern goes means all of
  them.
- **Trees** are always fixed. Their `value` is `[type, child, …]`, each child a tree or `null`; every name is a node
  type. CDRF gives the shape no meaning; the [[Chain profile]] reads a child per out port.
- **Read by name.** Any [[Expressions|expression]] in the space can read a parameter by its bare name (`scale`).
- **Imported** parameters are `alias:name`, set in a graph as `"acme:scale"`.
- **`codesigner:`** parameters configure codesigner's morphology library; see [[Chain profile]].

## Rules
- A feature may not share a name with a parameter, so a bare name is never ambiguous.
- A group may not contain itself, directly or through other groups.

## Reference
- [[Reference/03 Space and parameters#5. Parameters|§5 Parameters]]

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Features]]: parameters are features of the space
- [[Patterns]]: what groups hold
