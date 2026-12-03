---
title: Pipeline
tags: [node]
---
## Summary
What happens to a CDRF file on its way to a simulator. It is read and checked, **resolved** to plain numbers, laid
out as a tree, and written by a **converter** as a VSim, MJCF or URDF file plus a sidecar.

```
walker.cdrf ──read──▶ Document ──resolve──▶ Resolved ──layout──▶ tree ──convert──▶ walker.vsim + walker.vsim.json
                       (schema)     (validity, expressions,       (base, BFS,        (one per simulator)
                                     mass, drive defaults)          cycles)
```

## Details
- **Read.** `cdrf.read` parses the JSON and checks it against the JSON Schema, giving frozen dataclasses.
- **Validate.** `cdrf.validate` lists every problem, each with a JSON Pointer to where it is. Resolving
  a graph runs the same checks.
- **[[Resolve]].** Every feature gets its value, every expression is worked out, drive defaults are merged into
  joints, and masses are computed. After this, nothing is symbolic.
- **[[Layout]].** Converters that need a tree pick a base and lay the graph out from it.
- **[[Pipeline/Converters/index|Converters]].** Each writes one simulator's file and a [[Sidecar]] reporting what
  it couldn't hold.
- **[[Importers]].** The other way, once: a MuJoCo or URDF robot to a starting `.cdrf`.
- **[[Space hash]].** Alongside: how a space's identity is computed, so a graph can name exactly the space it
  came from.

Conversion is one way at runtime: an importer starts a CDRF file once, and no run reads a simulator file. See [[One-way conversion]].

## Contains
- [[Resolve]]: a graph to numbers
- [[Layout]]: a graph to a tree
- [[Space hash]]: a space's identity
- [[Pipeline/Converters/index|Converters]]: VSim, MJCF, URDF
- [[Importers]]: an existing robot to a starting CDRF file

## Relates To
- [[index|CDRF Wiki]]: parent
- [[Python API]]: these steps as calls
- [[Command line]]: these steps as commands
