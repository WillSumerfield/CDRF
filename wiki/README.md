# CDRF Wiki

Quartz v5 site for the project wiki. Pages live in `content/`; the rules and page template are in the repo's
`CLAUDE.md`.

```bash
./setup.sh                  # first time: fetches Quartz, installs packages and plugins
npx quartz build --serve    # http://localhost:8080
python3 check_links.py      # after a build: report broken links
```

Only the wiki's own files are committed (`content/`, `quartz.config.yaml`, `plugins/`, these scripts); `setup.sh`
fetches Quartz itself at a pinned commit.

`plugins/graph` is a local copy of `quartz-community/graph`, changed to colour nodes by Section (the `sections`
option in `quartz.config.yaml`), draw Nodes larger, ring the current page, keep labels readable and inside the view,
and show a Section legend. The sidebar graph shows only the pages listed under Contains and Relates To
(`linkHeadings`), and only lines to the current page (`focusLinks`); the full graph shows everything. Search its
source for "Wiki:" to find the changes.

`plugins/cdrf-json` is ours, and plain JavaScript with no build step (`node --test` in its folder runs its tests).
- It colours every `json` block by meaning, telling the format's own fields (from `cdrf.schema.json`) from names the
  author chose. The colours are in `styles/custom.scss`.
- A table whose first header is `Path` gives the notes for the JSON block above it, as tooltips. Each row has a path
  into the file (`space.node_types.Knee`, or `{ }` for the whole file), the note, and links. The build reports a path
  that isn't in the JSON. Use one such table per page.
