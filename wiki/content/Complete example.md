---
title: Complete example
tags: [leaf]
cssclasses: [wrap-code]
---
## Summary
One whole CDRF file, `examples/walker.cdrf`: a small kit of walker parts, and one two-legged robot built from it. Start
with the picture, skim the file, then use the table below it to see what each piece does.

## Details
### The robot
<svg viewBox="-100 -34 200 150" role="img" aria-label="Side view of the walker: a round torso, a leg of two knees and a flat foot on the right, and a leg of one knee and a ball foot on the left" style="display:block;width:100%;max-width:560px;margin:1rem auto;font-family:var(--codeFont);font-size:5px">
<circle cx="0" cy="0" r="30" fill="#9999a6"/>
<g stroke="#cc4d33" stroke-width="12" stroke-linecap="round" stroke-opacity="0.8"><path d="M30 0V50"/><path d="M30 50V90"/><path d="M-30 0V50"/></g>
<g fill="#84a59d"><rect x="28" y="90" width="4" height="20"/><circle cx="-30" cy="56" r="6"/></g>
<g fill="var(--light)" stroke="var(--dark)" stroke-width="0.8"><circle cx="30" cy="0" r="2"/><circle cx="30" cy="50" r="2"/><circle cx="30" cy="90" r="2"/><circle cx="-30" cy="0" r="2"/><circle cx="-30" cy="50" r="2"/></g>
<g fill="var(--dark)"><text x="0" y="2" text-anchor="middle" style="fill:#1a1a1a">torso</text><text x="42" y="2">e0</text><text x="42" y="27">l0: Knee, 5 cm</text><text x="42" y="52">e1</text><text x="42" y="72">l1: Knee, 4 cm</text><text x="42" y="92">e2</text><text x="42" y="105">f0: Foot/Flat</text><g text-anchor="end"><text x="-42" y="2">e3</text><text x="-42" y="27">r0: Knee, 5 cm</text><text x="-42" y="49">e4</text><text x="-42" y="60">f1: Foot/Ball</text></g></g>
</svg>

This is the robot in the file, seen from the side, drawn to scale with every joint at zero. Each coloured shape is a
**node** (a part). Each ringed dot is an **edge** (a join), and here every edge is a hinge with a motor. A `Knee` is one
leg segment; its motor turns the hinge at its top, and the last knee in a leg also supplies the motor for the foot's
hinge. The torso can slide forwards and back, move up and down, and pitch, but can't leave the plane of the picture.

### How the file is laid out

```text
cdrf, meta        format version; description and license
space             the catalogue: what may be built
├─ parameters     an overall scale, and a group called "feet"
├─ materials      plastic
├─ node_types     the parts: Torso, Knee, Foot/Flat, Foot/Ball
├─ edge_types     joins: torso–knee, knee–knee, knee–foot
└─ constraints    a rule every robot must keep
graph             one robot built from that catalogue
├─ space          which catalogue, by name and hash
├─ parameters     the scale this robot uses
├─ shared         one radius for all its knees
├─ nodes          its six parts
└─ edges          the five joins between them
```

The space allows many robots: longer legs, other feet, other knee lengths. The graph picks one. Changing only the
graph gives a different robot from the same catalogue, which is how a design search works.

### The whole file

```json
{
  "cdrf": "1.0",
  "meta": {"description": "A planar walker space: a torso with two leg slots, knees, and flat or ball feet.",
           "license": "Apache-2.0"},
  "space": {
    "name": "examples/walker",
    "parameters": {
      "scale": {"type": "real", "min": 0.5, "max": 2.0, "default": 1.0},
      "feet":  {"type": "group", "value": ["re:^Foot/.*"]}
    },
    "materials": {
      "plastic": {"density": 1000, "friction": {"static": 1.0, "dynamic": 1.0}, "restitution": 0}
    },
    "node_types": {
      "Torso": {
        "features": {
          "anchor": {"type": "anchor", "default": "planar", "values": {
            "free": null,
            "planar": {"joints": [
              {"type": "prismatic", "axis": [1, 0, 0], "driver": "none", "limit": [-100, 100]},
              {"type": "prismatic", "axis": [0, 0, 1], "driver": "none", "limit": [-100, 100]},
              {"type": "continuous", "axis": [0, 1, 0], "driver": "none"}]}
          }}
        },
        "ports": {"slot0": {"xyz": ["${0.03 * scale}", 0, 0], "rpy": [0, "${pi/2}", 0]},
                  "slot1": {"xyz": ["${-0.03 * scale}", 0, 0], "rpy": [0, "${pi/2}", 0]}},
        "body": {"collision": [{"sphere": {"radius": "${0.03 * scale}"}, "material": "plastic"}],
                 "visual": [{"sphere": {"radius": "${0.03 * scale}"}, "color": [0.6, 0.6, 0.65, 1]}]}
      },
      "Knee": {
        "features": {
          "length": {"type": "real", "min": 0.01, "max": 0.08, "default": 0.05, "unit": "m"},
          "radius": {"type": "real", "min": 0.004, "max": 0.01, "default": 0.006, "unit": "m", "shared": true}
        },
        "ports": {"in": {}, "out": {"xyz": ["${length}", 0, 0]}},
        "sites": {"tip": {"xyz": ["${length}", 0, 0], "sensor": {"kind": "force"}}},
        "body": {
          "collision": [{"frame": {"xyz": ["${length/2}", 0, 0], "rpy": [0, "${pi/2}", 0]},
                         "capsule": {"radius": "${radius}", "length": "${length}"}, "material": "plastic"}],
          "visual": [{"frame": {"xyz": ["${length/2}", 0, 0], "rpy": [0, "${pi/2}", 0]},
                      "capsule": {"radius": "${radius}", "length": "${length}"}, "color": [0.8, 0.3, 0.2, 1]}]
        },
        "drives": {"main": {"control": "torque", "gear": 0.93, "effort": 3.4, "velocity": 6.81,
                            "action_range": [-1, 1], "axis": [0, 1, 0], "limit": [-1.5, 1.5],
                            "dynamics": {"damping": 0.137, "armature": 0.0001}}}
      },
      "Foot/Flat": {
        "ports": {"in": {}},
        "body": {"collision": [{"frame": {"xyz": [0.01, 0, 0]}, "box": {"size": [0.02, 0.012, 0.004]},
                                "material": "plastic", "friction": {"static": 1.5, "dynamic": 1.2}}]}
      },
      "Foot/Ball": {
        "features": {"pattern": {"type": "enum", "values": ["plain", "spotted"], "default": "plain"}},
        "ports": {"in": {}},
        "body": {"collision": [{"frame": {"xyz": [0.006, 0, 0]}, "sphere": {"radius": 0.006}, "material": "plastic"}]}
      }
    },
    "edge_types": {
      "torso_knee": {"parent": "Torso", "parent_port": "re:slot[0-9]+", "child": "Knee",
                     "joints": [{"type": "revolute", "driver": "child", "initial": 0.5}]},
      "knee_foot":  {"parent": "Knee", "child": "@feet",
                     "joints": [{"type": "revolute", "driver": "parent"}]},
      "knee_knee":  {"parent": "Knee", "child": "Knee",
                     "joints": [{"type": "revolute", "driver": "child"}]}
    },
    "constraints": [
      {"node_type": "Knee", "expr": "length >= 2 * radius", "description": "a knee is longer than it is wide"}
    ]
  },
  "graph": {
    "space": {"name": "examples/walker", "hash": "sha256:c125faa2d46b69282052d993ebf30aa02fa1ad92a428d83eb1e3f35cec101cb8"},
    "parameters": {"scale": 1.0},
    "shared": {"Knee": {"radius": 0.006}},
    "nodes": {
      "torso": {"type": "Torso", "features": {"anchor": "planar"}},
      "l0":    {"type": "Knee", "features": {"length": 0.05}},
      "l1":    {"type": "Knee", "features": {"length": 0.04}},
      "f0":    {"type": "Foot/Flat"},
      "r0":    {"type": "Knee"},
      "f1":    {"type": "Foot/Ball", "features": {"pattern": "spotted"}}
    },
    "edges": {
      "e0": {"type": "torso_knee", "parent": "torso", "parent_port": "slot0", "child": "l0"},
      "e1": {"type": "knee_knee",  "parent": "l0", "child": "l1"},
      "e2": {"type": "knee_foot",  "parent": "l1", "child": "f0"},
      "e3": {"type": "torso_knee", "parent": "torso", "parent_port": "slot1", "child": "r0", "initial": [-0.5]},
      "e4": {"type": "knee_foot",  "parent": "r0", "child": "f1"}
    }
  }
}
```

### What each piece does

| In the file | What it says | More |
|---|---|---|
| `"scale"` | The whole space has one size knob, from 0.5 to 2. Only the torso's size and slots use it. | [[Parameters]] |
| `"feet"`, then `"@feet"` | `feet` names every type starting `Foot/`, so one edge type covers both feet. | [[Patterns]] |
| `"plastic"` | A density, from which masses are worked out, plus friction and bounce. | [[Materials]] |
| `"anchor"` | The torso may float freely or stay in a plane. This robot picks `planar`. | [[Anchors]] |
| `"ports"` | Where parts connect. The torso has two slots; a knee has an `in` at the top and an `out` at its far end. | [[Ports]] |
| `"length"` | Each knee picks its own length, from 1 to 8 cm. `r0` doesn't, so it gets the default, 5 cm. | [[Features]] |
| `"shared": true` | Every knee in a robot has the same radius, set once under the graph's `shared`. | [[Features]] |
| `"${length}"` | Worked out from the features: a longer knee gets a longer capsule and an `out` port further away. | [[Expressions]] |
| `"body"` | The shapes used for contact (`collision`) and for drawing (`visual`). | [[Shapes]] |
| `"sites"` | A named point at the knee's far end, with a force sensor. | [[Sites]], [[Sensors]] |
| `"drives"` | The knee's motor, with the axis and limits for the hinges it turns. | [[Drives]] |
| `"pattern"` | A feature of your own. No shape uses it, so converters copy it into the sidecar. | [[Features]], [[Sidecar]] |
| `"knee_knee"` | A knee may hang off another knee, on a hinge. `"driver": "child"` means the lower knee's motor turns it. | [[Joints]] |
| `"constraints"` | A knee must be at least as long as it is wide. | [[Constraints]] |
| `"hash"` | The space's fingerprint. If the catalogue changes, the hash no longer matches and `cdrf check` says so. | [[Space hash]] |
| `"nodes"`, `"edges"` | The six parts and five joins in the picture. Each names its type from the space. | [[Nodes]], [[Edges]] |

### Try it
Run these in the folder that holds `examples/`:

```bash
cdrf check examples/walker.cdrf      # a valid file prints nothing
cdrf inspect examples/walker.cdrf    # the space and the robot, summarised
cdrf convert examples/walker.cdrf --to mjcf -o out/walker.xml
```

The last one writes a MuJoCo model, plus `out/walker.xml.json`, the [[Sidecar]]: what MuJoCo couldn't hold, and any
defaults filled in. Use `--to vsim` or `--to urdf` (and a matching file name) for the other formats.

This file has no tendons, couplings, collision groups or imports. `examples/gripper.cdrf` has the first three; see
[[Concepts/Space/Hyperedge types/index|Hyperedge types]], [[Collision]] and [[Imports]].

## Relates To
- [[index|CDRF Wiki]]: parent
- [[Concepts/Space/index|Space]]: the first half of the file
- [[Concepts/Graph/index|Graph]]: the second half
- [[Writing a space]]: build a smaller file yourself, step by step
- [[Command line]]: the commands above
