---
title: Assets
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]].

## Summary
Assets are the files a space needs besides itself: meshes and textures. Each is listed with a hash of its bytes, so
swapping a mesh for a different one changes the space's identity.

An illustration (the walker uses no files):

```json
"assets": {"meshes/knee.obj": "sha256:3b7e…"}
```

## Details
- Paths are relative to the `.cdrf` file, use `/`, are never absolute and never contain `..`. A space and its
  assets travel as one directory.
- Mesh files carry geometry only. Mass comes from the space: a density (the shape's or its [[Materials|material]]'s)
  times the mesh's volume, or an explicit inertial.
- Meshes are in metres; a body's `scale` stretches them.
- Saving a document (`cdrf.save`) copies its assets beside the new file.

## Rules
- Every referenced file must be listed, and its SHA-256 must match. A missing file or wrong hash is refused.

## In simulators
MJCF and URDF reference meshes by relative path and copy them beside the output. VSim references them by absolute
path, so its file only works where the meshes are. MuJoCo reads only binary STL, so an ASCII
STL is rewritten as binary when saved.

## Reference
- [[Reference/03 Space and parameters#4.2 Assets|§4.2 Assets]]

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Shapes]]: where meshes are used
- [[Space hash]]: assets enter it through their hashes
