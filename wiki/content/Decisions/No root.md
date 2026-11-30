---
title: No root
tags: [leaf]
---
## Summary
A CDRF graph has no root. How a part is held to the world is an [[Anchors|anchor]] feature on that part, and where a
tree converter starts is the [[Torso]], else the first anchored node.

## Details
- **Why.** A root is a fact about how a file is written, not about the robot. Rails, multiple anchored bases,
  loops and two-armed robots all fit without a special case.
- **Consequence.** Converters pick a base ([[Layout]]); the physics doesn't depend on which. The format allows loops and
  several anchors, but today's converters refuse both.
- The torso flag came later, so a robot can still say "build out from here" without becoming a tree.

## Relates To
- [[Decisions/index|Decisions]]: parent
- [[Layout]]: how a base is picked
- [[Anchors]]: holding parts to the world
