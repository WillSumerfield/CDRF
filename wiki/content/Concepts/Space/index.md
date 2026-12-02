---
title: Space
tags: [node]
---
> **Lives in:** the space. It *is* the space.

## Summary
A space is a catalogue of robot parts plus the rules for putting them together. It doesn't describe any one robot;
it describes every robot you're allowed to build. A design search works inside a space, and each robot it tries is a
[[Concepts/Graph/index|graph]] drawn from it.

The walker's space has four kinds of part (a torso, knees, two kinds of foot), one material, three ways of joining
parts, and one rule:

```json
"space": {"name": "examples/walker",
          "parameters": {"scale": {…}, "feet": {…}},
          "materials": {"plastic": {…}},
          "node_types": {"Torso": {…}, "Knee": {…}, "Foot/Flat": {…}, "Foot/Ball": {…}},
          "edge_types": {"torso_knee": {…}, "knee_knee": {…}, "knee_foot": {…}},
          "constraints": [{"node_type": "Knee", "expr": "length >= 2 * radius"}]}
```

## Details
- **Name.** Every space has one. A name starting `codesigner/` means that codesigner library builds its bodies, and
  `config` records how it was set up; any other name is a free label.
- **Identity.** A space is known by its name *and* its [[Space hash]], so two different spaces can't be mistaken for
  each other even if they share a name. A graph always names its space by both.
- **Contents:**
  - [[Concepts/Space/Node types/index|Node types]]: the kinds of part.
  - [[Concepts/Space/Edge types/index|Edge types]]: the permitted joins.
  - [[Concepts/Space/Hyperedge types/index|Hyperedge types]]: couplings and tendons spanning several parts.
  - [[Parameters]]: knobs for the whole space, and named groups of types.
  - [[Materials]]: density, friction, contact.
  - [[Settings]]: simulator settings for the whole space.
  - [[Collision]] and [[Constraints]]: who touches whom, and rules every robot keeps.
  - [[Imports]] and [[Assets]]: other spaces and files this one uses.
- **Sharing.** A space can be shared alone (a catalogue), with one graph (a robot and its catalogue), or a graph can
  be shared alone and point to its space by name and hash.

## Rules
- A space is valid when its expressions type-check, every pattern matches something, everything it references
  (materials, assets, groups, drives) exists, and its imports resolve. It is checked with every feature at its
  default.
- A `codesigner/` space must match what that library writes today; a reader that has the library refuses one that
  differs, naming the differences.
- Unknown keys are refused everywhere except inside `config`. Put your own data in [[Features]].

## Reference
- [[Reference/03 Space and parameters|§4–5 Space and parameters]]

## Contains
- [[Concepts/Space/Node types/index|Node types]]: the kinds of part
- [[Concepts/Space/Edge types/index|Edge types]]: the permitted joins
- [[Concepts/Space/Hyperedge types/index|Hyperedge types]]: couplings, tendons, linkages
- [[Parameters]]: space-wide features and groups
- [[Materials]]: density, friction, contact
- [[Settings]]: simulator settings
- [[Collision]]: collision groups and exclusions
- [[Constraints]]: rules every graph keeps
- [[Imports]]: using another space's types
- [[Assets]]: meshes and textures, hashed

## Relates To
- [[Concepts/index|Concepts]]: parent
- [[Concepts/Graph/index|Graph]]: a robot drawn from a space
- [[Space hash]]: how a space is identified
