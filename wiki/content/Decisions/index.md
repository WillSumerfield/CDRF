---
title: Decisions
tags: [node]
---
## Summary
Choices made in designing CDRF, and why, so they aren't undone by accident.

## Contains
- [[One-way conversion]]: CDRF → simulator files; importers only start a file, once
- [[Sidecar, not embedding]]: a JSON file of its own, not custom tags in a simulator file
- [[No root]]: graphs, anchors as features
- [[Edge types are permissions]]: joins are listed, not inferred
- [[Expressions are not code]]: a tiny language, never `eval`
- [[Cylinders become capsules in VSim]]: kept honest in the format, emulated in one converter

## Relates To
- [[index|CDRF Wiki]]: parent
