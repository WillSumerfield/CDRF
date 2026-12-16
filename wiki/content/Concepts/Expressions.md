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
- **The language.** Standard Starlark with floating-point math, `True`/`False`, `and`/`or`/`not`,
  `a if condition else b`, and `pow(a, b)`. It supports lists, dictionaries and comprehensions.
- **Functions.** Put reusable functions in separate hash-pinned `.star` modules declared in `space.modules`.
  Reference them as `rules.function(...)`; `load` resolves declared logical module aliases.
- **Scope.** Own features and parameters retain their names. Edges also read `parent.length` and
  `child.length`; hyperedges read member roles; imported parameters use their qualified aliases.
- **Graph data.** `graph.nodes("#motor")` and other queries can drive both constraints and geometry.
  Explicit feature/declaration reads are lazy; cycles report a dependency chain.

## Rules
- CDRF 4.0 is a clean language break: legacy operators and 3.0 documents are rejected.
- Source never executes as Python. Only explicit capabilities are available, with no arbitrary I/O or imports.
- Authors are trusted; application cancellation and resource limits guard accidental runaways.
- Missing reads, division by zero, domain and type errors identify the formula. Use explicit fallbacks
  for optional features and empty aggregates.
- Features remain literal inputs; functions and measurements contain reusable calculations.

## Reference
- [[Reference/02 Values#3.1 Expressions|§3.1 Expressions]]: the grammar
- [[Reference/02 Values#3.2 Scope|§3.2 Scope]]: what a name reads where

## Relates To
- [[Concepts/index|Concepts]]: parent
- [[Features]]: what expressions read
- [[Where]]: boolean expressions on edge types
- [[Resolve]]: where every expression is worked out
- [[Expressions are not code]]: the runtime capability boundary
