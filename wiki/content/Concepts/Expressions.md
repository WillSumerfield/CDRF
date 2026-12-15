---
title: Expressions
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]]. A graph only sets values; it never writes expressions.

## Summary
An expression is a number (or string, or bool) worked out from features. A knee's far port sits wherever its length
says, so the walker writes the position as a formula instead of a number:

```json
"ports": {"out": {"xyz": ["${length}", 0, 0]}},
"body": {"collision": [{"frame": {"xyz": ["${length/2}", 0, 0], "rpy": [0, "${pi/2}", 0]},
                        "capsule": {"radius": "${radius}", "length": "${length}"}}]}
```

Change one knee's `length` and its port, shape and mass all follow.

## Details
- **Where.** Any field marked **E** in the [[Reference/index|Reference]] takes a literal or an expression.
- **Two forms.** A string that is exactly `"${…}"` gives the value itself (a number stays a number). `${…}` inside a
  longer string gives text, e.g. `"meshes/finger_${size}.stl"`. Numbers are written as JavaScript writes them (`3`,
  not `3.0`).
- **The language.** Arithmetic `+ - * / **`, comparisons, `&& || !`, `c ? a : b`, `pi`, strings in single quotes,
  and the functions `sin cos tan asin acos atan atan2 sqrt abs min max clamp`.
- **What a name reads.** A bare name is the element's own feature, else a space [[Parameters|parameter]]. In an
  edge type, `parent.length` and `child.length` read the two nodes; in a hyperedge type, `<role>.<f>`. An imported
  parameter is `alias.name`.
- **What it can't read.** Anything about where a node sits in a robot. A type means the same thing wherever it is
  used.

## Rules
- No loops, assignments or user functions, and an implementation must never run an expression as host-language code
  (no `eval`).
- Names take no spaces: `parent.length`, not `parent . length`. Namespaces and imports use full dot paths.
  A colon separates conditional branches: `c ? a : b`.
- Division by zero, a domain error (`sqrt(-1)`) or a type mismatch is an error naming the field.
- In an edge type whose end is a [[Patterns|pattern]], read only features every matched type defines. This is
  checked when the space loads.

## Reference
- [[Reference/02 Values#3.1 Expressions|§3.1 Expressions]]: the grammar
- [[Reference/02 Values#3.2 Scope|§3.2 Scope]]: what a name reads where

## Relates To
- [[Concepts/index|Concepts]]: parent
- [[Features]]: what expressions read
- [[Where]]: boolean expressions on edge types
- [[Resolve]]: where every expression is worked out
- [[Expressions are not code]]: why the language is so small
