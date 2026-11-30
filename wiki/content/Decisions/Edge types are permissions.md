---
title: Edge types are permissions
tags: [leaf]
---
## Summary
Which parts may join is listed explicitly, one [[Concepts/Space/Edge types/index|edge type]] per kind of join. A
graph edge is valid only against the edge type it names; nothing is inferred from shapes or ports.

## Details
- **Why.** A design search must never build a robot the space didn't allow. Listing joins makes the rule set
  checkable, and lets each join carry its own joints, mate and compliance.
- **Keeping it short.** [[Patterns]] (`@group`, `re:`) and [[Where]] let one edge type cover many pairs.
- **Orientation** of a part is a plain feature or port choice, not a special field.

## Relates To
- [[Decisions/index|Decisions]]: parent
- [[Concepts/Space/Edge types/index|Edge types]]: what they are
