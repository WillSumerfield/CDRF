---
title: Reference
tags: [node]
spec_title: CDRF 1.0 — Co-Design Robot Format
---
<!-- wiki -->
## Summary
The normative spec, one page per chapter. `SPEC.md` is generated from these pages (`python3 wiki/build_spec.py`),
so edit them, not it.

Every table lists each field once: its **Value** (type, domain, unit), its **Default** (what leaving it out means; —
when there is none) and its **Meaning**. **req** marks a required field; a nested field marked **req** is required
only when its parent is given. **E** marks a field that takes a literal or an [[Expressions|expression]]. Nested fields are written dotted, e.g. `friction.static`. The rules a table can't hold
follow it as numbered lists.

## Preamble
<!-- /wiki -->
CDRF describes co-designed robots: a **space** of parts and the ways they may join, and **graphs**, robots drawn
from a space. It is simulator-neutral; converters turn a graph into a simulator's own robot file.

The structure of a file is defined by `src/cdrf/schema/cdrf.schema.json` (JSON Schema 2020-12). This specification
defines what the structure means and the rules the schema cannot express. Where they disagree, this specification is
wrong and should be fixed. The key words **must**, **must not** and **may** are normative.

Examples: `examples/walker.cdrf` (a planar walker), `examples/gripper.cdrf` (rails, tendons, couplings, a soft pad).
<!-- wiki -->

## Contains
- [[Reference/01 Terms and files|§1–2 Terms and files]]: terms, top-level keys, assets, units, frames, identifiers
- [[Reference/02 Values|§3 Values]]: expressions, scope, features, patterns
- [[Reference/03 Space and parameters|§4–5 Space and parameters]]: the space object, imports, assets, parameters
- [[Reference/04 Node types|§6 Node types]]: ports, sites, bodies, drives, anchors
- [[Reference/05 Materials and edge types|§7 Materials and edge types]]: materials, edge types, joints
- [[Reference/06 Hyperedge types|§8 Hyperedge types]]: couplings, tendons, slider-cranks
- [[Reference/07 Collision and constraints|§9 Collision and constraints]]
- [[Reference/08 Graph|§10 Graph]]: the graph object and validity
- [[Reference/09 Converters|§11 Converters]]: names, trees, anchors, the sidecar, each target
- [[Reference/10 Hash and defaults|§12–13 Hash and defaults]]
- [[Reference/11 Chain profile|§14 Chain profile]]
- [[Reference/12 Importers|§15 Importers]]: MJCF and URDF robots in

## Relates To
- [[index|CDRF Wiki]]: parent
- [[Concepts/index|Concepts]]: what each thing is, in plain words
<!-- /wiki -->
