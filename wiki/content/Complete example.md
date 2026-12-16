---
title: Complete example
tags: [leaf]
cssclasses: [wrap-code]
---
## Summary
One whole CDRF file, `examples/walker.cdrf`: a small kit of walker parts, and one two-legged robot built from it. Start
with the picture, then hover over the file to see what each section does. The table below it has the same notes.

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
Hover over any line to highlight its section and see what it does. Click or tap to keep the note open, so you can
follow its links; click again or press Esc to close it. The colours show what each piece is:

<p class="json-key"><span class="j-section">section</span> <span class="j-field">field</span> <span class="j-name">name the author chose, or a use of it</span> <span class="j-string">text or fixed word</span> <span class="j-number">number, true, false or null</span> <span class="j-expr">expression or pattern</span></p>

```json
{
  "cdrf": "4.0",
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
      "torso_knee": {"child_port": "in", "parent": "Torso", "parent_port": "re:slot[0-9]+", "child": "Knee",
                     "joints": [{"type": "revolute", "driver": "child", "initial": 0.5}]},
      "knee_foot":  {"parent_port": "out", "child_port": "in", "parent": "Knee", "child": "@feet",
                     "joints": [{"type": "revolute", "driver": "parent"}]},
      "knee_knee":  {"parent_port": "out", "child_port": "in", "parent": "Knee", "child": "Knee",
                     "joints": [{"type": "revolute", "driver": "child"}]}
    },
    "constraints": [
      {"node_type": "Knee", "expr": "length >= 2 * radius", "description": "a knee is longer than it is wide"}
    ]
  },
  "graphs": {
    "walker": {
      "space": {"name": "examples/walker", "hash": "sha256:146723f6e40f18581a54cd49887bbd59467c72cbebaf4837144c6b347727eb82"},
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
        "e0": {"child_port": "in", "type": "torso_knee", "parent": "torso", "parent_port": "slot0", "child": "l0"},
        "e1": {"parent_port": "out", "child_port": "in", "type": "knee_knee",  "parent": "l0", "child": "l1"},
        "e2": {"parent_port": "out", "child_port": "in", "type": "knee_foot",  "parent": "l1", "child": "f0"},
        "e3": {"child_port": "in", "type": "torso_knee", "parent": "torso", "parent_port": "slot1", "child": "r0", "initial": [-0.5]},
        "e4": {"parent_port": "out", "child_port": "in", "type": "knee_foot",  "parent": "r0", "child": "f1"}
      }
    }
  }
}
```

### What each piece does

| Path | What it says | More |
|---|---|---|
| `{ }` | A CDRF file is JSON. It holds a `space`, named `graphs`, or both, as here. Unknown keys are refused, except inside a space's `config`. | [[01 Terms and files\|Terms and files]] |
| `cdrf` | The version of the format this file is written in. | [[01 Terms and files\|Terms and files]] |
| `meta` | Notes about the file. They sit outside the space, so they never change its hash. | [[01 Terms and files\|Terms and files]] |
| `space` | The catalogue: every kind of part, every join allowed between them, and the rules. It describes every robot you may build, not one robot. | [[Concepts/Space/index\|Space]] |
| `space.parameters` | Values for the whole space. Any expression can read the numbers here, and a graph may set the ones with a `default`. | [[Parameters]] |
| `space.parameters.scale` | One size knob, from 0.5 to 2. Only the torso's size and slots use it. | [[Parameters]] |
| `space.parameters.feet` | A group: `feet` names every type starting `Foot/`, so `@feet` below covers both feet. | [[Patterns]] |
| `space.materials` | What parts are made of. Plastic has a density, from which masses are worked out, plus friction and bounce. | [[Materials]] |
| `space.node_types` | The kinds of part. The slash in `Foot/Flat` is only part of its name, but lets one pattern match every foot. | [[Concepts/Space/Node types/index\|Node types]] |
| `space.node_types.Torso` | A ball with two slots for legs. | [[Concepts/Space/Node types/index\|Node types]] |
| `space.node_types.Torso.features.anchor` | How the torso is held to the world. This robot picks `planar`. | [[Anchors]] |
| `space.node_types.Torso.features.anchor.values.free` | The torso floats: nothing holds it to the world. | [[Anchors]] |
| `space.node_types.Torso.features.anchor.values.planar` | Three joints from the world to the torso: slide in x, slide in z, and turn about y. No motor drives them. | [[Anchors]], [[Joints]] |
| `space.node_types.Torso.ports` | Two places for legs, on opposite sides. They move outwards as `scale` grows, and are turned so the legs point down. | [[Ports]] |
| `space.node_types.Torso.body` | A sphere used for contact (`collision`) and one for drawing (`visual`). Both grow with `scale`. | [[Shapes]] |
| `space.node_types.Knee` | One leg segment: a capsule with a motor and a force sensor. | [[Concepts/Space/Node types/index\|Node types]] |
| `space.node_types.Knee.features` | The knobs on each knee. | [[Features]] |
| `space.node_types.Knee.features.length` | Each knee picks its own length, from 1 to 8 cm. `r0` doesn't, so it gets the default, 5 cm. | [[Features]] |
| `space.node_types.Knee.features.radius` | `shared` means every knee in a robot has the same radius, set once under the graph's `shared`. | [[Features]] |
| `space.node_types.Knee.ports` | Where a knee connects: `in` at the top and `out` at its far end. `${length}` is an expression, so `out` is further away on a longer knee. | [[Ports]], [[Expressions]] |
| `space.node_types.Knee.sites` | A named point at the knee's far end, with a force sensor. | [[Sites]], [[Sensors]] |
| `space.node_types.Knee.body` | A capsule for contact and one for drawing. Both use expressions, so they follow the knee's `length` and `radius`. | [[Shapes]], [[Expressions]] |
| `space.node_types.Knee.drives` | The knee's motor. It also gives the axis, limits and damping of the hinges it turns, so the edge types don't repeat them. | [[Drives]] |
| `space.node_types.Foot/Flat` | A flat box foot. Its shape replaces the plastic's friction with more grip. | [[Shapes]], [[Materials]] |
| `space.node_types.Foot/Ball` | A ball foot. | [[Shapes]] |
| `space.node_types.Foot/Ball.features` | `pattern` is a feature of your own. No shape uses it, so converters copy it into the sidecar. | [[Features]], [[Sidecar]] |
| `space.edge_types` | The joins allowed. If no edge type allows a connection, a robot can't have it. | [[Concepts/Space/Edge types/index\|Edge types]] |
| `space.edge_types.torso_knee` | A knee may hang off either torso slot, on a hinge. The knee's motor turns it, and it starts at 0.5 rad. | [[Joints]], [[Patterns]] |
| `space.edge_types.knee_foot` | Any foot may go on the end of a knee. `"driver": "parent"` means that knee's motor turns the hinge, so a foot needs no motor. | [[Joints]], [[Patterns]] |
| `space.edge_types.knee_knee` | A knee may hang off another knee, on a hinge. `"driver": "child"` means the lower knee's motor turns it. | [[Joints]] |
| `space.constraints` | A rule every robot must keep: a knee must be at least as long as it is wide. | [[Constraints]] |
| `graphs.walker` | One robot built from the space, named `walker`: its parts, its joins and its values. A file may hold many. | [[Concepts/Graph/index\|Graph]] |
| `graphs.walker.space` | Which space this robot uses. The hash is the space's fingerprint: if the catalogue changes, it no longer matches and `cdrf check` says so. | [[Space hash]] |
| `graphs.walker.parameters` | The scale this robot uses. | [[Parameters]] |
| `graphs.walker.shared` | One radius for all of this robot's knees. | [[Feature values]] |
| `graphs.walker.nodes` | The six parts in the picture. Each names its type and sets any features it needs to; the rest take their defaults. | [[Nodes]] |
| `graphs.walker.edges` | The five joins in the picture. Each names its edge type and the two parts. Ports default to the parent's `out` and the child's `in`. | [[Edges]] |
| `graphs.walker.edges.e3.initial` | This hinge starts at −0.5 rad instead of the edge type's 0.5. There is one entry per joint. | [[Edges]] |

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
