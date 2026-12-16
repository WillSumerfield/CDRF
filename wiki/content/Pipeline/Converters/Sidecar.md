---
title: Sidecar
tags: [leaf]
---
## Summary
No simulator file can hold everything CDRF can describe. The sidecar is a small JSON file written next to the
output (`walker.vsim` → `walker.vsim.json`) that reports what was lost or changed. A slice of the walker's VSim sidecar:

```json
{"cdrf": "4.0", "target": "vsim",
 "space": {"name": "examples/walker", "hash": "sha256:c125…"},
 "applied": {},
 "user_features": {"f1": {"pattern": "spotted"}},
 "report": [{"element": "nodes/torso", "what": "stage mass 1e-05 kg, inertia 1e-10 kg m²", "action": "default"},
            {"element": "nodes/l0/body/collision/0", "what": "friction is set through VSim's API, not its file",
             "action": "dropped"}]}
```

## Details
- **`report`**: one entry per thing defaulted, emulated or dropped, with the `element` (a path into the graph), `what` it
  was, and the `action`: `default` (a value the converter picked), `emulated` (built another way) or `dropped`.
- **`applied`**: what a runtime helper (`cdrf.convert.vsim.apply`) should set up through the simulator's API after
  loading. Empty today.
- **`user_features`**: every [[Features|user feature]] by element id, passed through untouched.
- **`space`**: which space the robot came from.
- **`tags`**: when any element has tags, maps `nodes`, `edges` and `hyperedges` to their original graph-element ids
  and sorted qualified tag names. Kind separation keeps equal ids distinct; merged nodes retain separate entries.
  Tag-free outputs omit this field. Tags are retained metadata and do not cause strict conversion to fail.

## Rules
- A converter prefers, in order: native; sidecar with a helper; emulate and report; drop and report.
- With `--strict`, emulating or dropping refuses the conversion instead; defaults are still allowed.

## Reference
- [[Reference/09 Converters#11.4 What the target cannot hold|§11.4 What the target cannot hold]]

## Relates To
- [[Pipeline/Converters/index|Converters]]: parent
- [[Sidecar, not embedding]]: why it's a separate file
