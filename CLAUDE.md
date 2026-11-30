## Wiki

The project wiki is the source of truth for the project's thinking. It lives in `wiki/`, with pages in
`wiki/content/`.

- **Read first.** Before starting a task, read the relevant Section Node and pages.
- **View it.** `cd wiki && ./setup.sh` once (fetches Quartz), then `npx quartz build --serve` →
  http://localhost:8080.

### Terms

- **Node**: a page whose main job is to group other pages (its children); it may also have content of its own. It is
  a folder's `index.md`. A **Leaf** is a page about one specific thing, with no children. A Leaf is promoted to a
  Node once pages hang off it: move `X.md` to `X/index.md` and rewrite every link to it.
- **Parent**: every page has exactly one, which is the folder it sits in (a Section's Parent is the home page). Any
  other connection is a link in Relates To.
- **Sections** (top-level folders):
  - `Concepts`: what each part of a CDRF file is, in plain words then technically.
  - `Reference`: the normative spec: every field, its domain and default, and the rules; SPEC.md is generated from these pages.
  - `Pipeline`: what happens to a file: resolve, layout, hashing and each converter.
  - `Guides`: how to do a task: the CLI, the Python API, writing a space, exporting from codesigner.
  - `Decisions`: choices made in the format and why.

### Rules

1. **New topics get pages, with permission.** When a session explores something with no page, propose the page and
   ask first. Show the draft for confirmation before finishing.
2. **Ask before big changes.** Big changes to existing pages also need asking first. Small edits (a line, a link, a
   fix) go ahead and are listed in the final message.
3. **Keep the glossary in step.** `Concepts/Glossary` lists every term. A page's Summary must agree with its glossary
   line. When a definition changes, update both in the same task.
4. **Commits.** Commit wiki changes yourself, in small commits of their own, separate from code changes. Never push
   unasked, and never delete a page unasked.

### Page template

```markdown
---
title: <Page>
tags: [leaf]          # or [node]
---
## Summary
1–2 sentences: what this is at a high level.

## Details
What we've learned or noted.

## Contains            <- Nodes only
- [[Child]]: few words

## Relates To
- [[Parent]]: parent
- [[Other]]: few words on why (repeat links from above)
```

### Links

The graph draws edges only from links, so the first Relates To bullet is always the Parent.

- **Leaves** are linked by name: `[[Some Leaf]]`.
- **Nodes** must be linked by full path: `[[Section/Topic/index|Topic]]`. A bare `[[Topic]]` does not resolve to a
  folder index.

After editing, check that no link is broken:

```bash
cd wiki && npx quartz build && python3 check_links.py
```

If `npx quartz build --serve` is running, stop it first and restart it afterwards: a separate build overwrites the
server's files (pages 404 or show an empty graph), and the server's own quick rebuilds can report false broken links
for new pages.

### CDRF pages

- **Reference is the spec.** `content/Reference/` is normative; `../SPEC.md` is generated from it by
  `python3 build_spec.py` (`tests/test_spec_fresh.py` fails when it is stale). Never edit `SPEC.md`. Text between
  `<!-- wiki -->` and `<!-- /wiki -->` is wiki-only and left out of `SPEC.md`.
- **Reference tables** are Field / Value / Default / Meaning, nested fields dotted, numbered rules after each table,
  footnotes (`*`, `†`) for terms a table leans on. A default says what leaving the field out means, checked against
  the schema and code; `—` when there is none. Only §13's defaults enter the space hash.
- **Concept pages** open with a `> **Lives in:**` line (space, graph or both), then Summary (plain words and an
  example from `examples/walker.cdrf`, else `gripper.cdrf`; say so when it is from neither), Details (technical), Rules, In simulators (VSim / MJCF / URDF: check
  each claim against the converter code when writing it), Reference (links to the exact Reference heading), Contains (Nodes), Relates To.
- **Known gaps.** Where a converter or the validator falls short of the spec, keep the spec and list the gap under
  `Pipeline/Converters/index` → Known gaps. Remove it there, and wherever pages link to it, once fixed.
