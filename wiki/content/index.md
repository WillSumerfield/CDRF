---
title: CDRF Wiki
tags: [node]
---
## Summary
**CDRF**, the Co-Design Robot Format, is a JSON format for describing robots that are being *designed*, not just
simulated. Instead of one fixed robot, a CDRF file can describe a whole catalogue of parts and the rules for putting
them together, and then any number of robots built from it. Converters turn a robot into a VSim, MuJoCo
(MJCF) or URDF file.

**To see one right away, open the [[Complete example]]**: a whole file, a picture of the robot it describes, and what
each piece does.

## Details
A CDRF file has two halves, and may hold either or both:

- **The space** is the catalogue: every kind of part, and every way they're allowed to join. Think of a box of
  construction pieces and the instructions saying which pieces click together.
- **The graph** is one robot: these particular pieces, clicked together like this.

A design search works inside one space and produces graphs. Each graph names the space it came from by name and a
fingerprint (the [[Space hash]]), so it can't be mixed up with a different version of the catalogue.

Most examples in this wiki come from `examples/walker.cdrf` ([[Complete example|shown in full]]): a torso with two leg slots, knees, and flat or ball
feet. Tendons, couplings and collision groups come from `examples/gripper.cdrf`; anything from neither says so.

### What's in a space
- **[[Concepts/Space/Node types/index|Node types]]**: the kinds of part. A knee is a node type: a plastic capsule
  with a socket at each end and a motor (cut down here).

  ```json
  "Knee": {"ports": {"in": {}, "out": {"xyz": ["${length}", 0, 0]}}, "drives": {"main": {"control": "torque", …}}}
  ```
- **[[Concepts/Space/Edge types/index|Edge types]]**: the permitted joins. "A knee may hang off another knee, on a
  hinge the lower knee's motor turns."

  ```json
  "knee_knee": {"parent_port": "out", "child_port": "in", "parent": "Knee", "child": "Knee", "joints": [{"type": "revolute", "driver": "child"}]}
  ```
- **[[Concepts/Space/Hyperedge types/index|Hyperedge types]]**: mechanisms spanning several parts, like a tendon down
  a finger or two joints geared together.
- **[[Features]]**: the knobs on each part. A knee's `length` can be anything from 1 to 8 cm; each knee in a robot
  picks its own.

  ```json
  "length": {"type": "real", "min": 0.01, "max": 0.08, "default": 0.05}
  ```
- **[[Parameters]]**: knobs for the whole space, like an overall `scale`, and named groups of part types such as
  `@feet`.
- **[[Materials]]**: what parts are made of: density, friction, bounce.

  ```json
  "plastic": {"density": 1000, "friction": {"static": 1.0, "dynamic": 1.0}}
  ```
- **[[Collision]]** and **[[Constraints]]**: who may bump into whom, and rules every robot must keep ("a knee is
  longer than it is wide").

### What's in a graph
- **[[Nodes]]**: the parts.

  ```json
  "l0": {"type": "Knee", "features": {"length": 0.05}}
  ```
- **[[Edges]]**: the joins, each naming the edge type that allows it.

  ```json
  "e1": {"parent_port": "out", "child_port": "in", "type": "knee_knee", "parent": "l0", "child": "l1"}
  ```
- **[[Hyperedges]]**: the tendons and couplings, bound to particular parts.
- Values for free parameters and shared features, and which node is the [[Root]].

### What happens to a file
It is checked, [[Resolve|resolved]] to plain numbers, laid out as a tree, and written by a
[[Pipeline/Converters/index|converter]], with a [[Sidecar]] listing anything the simulator couldn't hold. See
[[Pipeline/index|Pipeline]].

### Where to go next
- New to CDRF: the [[Complete example]], then [[Concepts/index|Concepts]], starting with [[Concepts/Space/index|Space]].
- Writing a file: [[Writing a space]], then [[Reference/index|Reference]] for every field.
- Using it: [[Python API]], [[Command line]].
- Why it is the way it is: [[Decisions/index|Decisions]].
- A word you don't know: [[Glossary]].

In the graph view, colour shows the Section, larger dots are Nodes (pages that group others), and the ringed dot is
the page you are on.

## Contains
- [[Complete example]]: a whole file, with a picture and what each piece does
- [[Concepts/index|Concepts]]: what each part of a CDRF file is, in plain words then technically
- [[Reference/index|Reference]]: the normative spec; SPEC.md is generated from these pages
- [[Pipeline/index|Pipeline]]: what happens to a file: resolve, layout, hashing, converters
- [[Guides/index|Guides]]: the CLI, the Python API, writing a space
- [[Decisions/index|Decisions]]: choices made in the format and why
