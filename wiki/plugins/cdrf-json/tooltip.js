// Tooltips for the JSON block that index.js linked to a "Path" table.
// Hover: highlight the innermost section and show its note. Click or tap: pin it, so its links can be used.
(() => {
  function setup() {
    const code = document.querySelector("code[data-json-noted]");
    const table = document.querySelector("table[data-json-notes]");
    if (!code || !table) return;

    const lines = [...code.querySelectorAll("[data-line]")];
    const notes = [...table.querySelectorAll("tr[data-json-lines]")].map((row) => {
      const [start, end] = row.dataset.jsonLines.split("-").map(Number);
      return { row, start, end };
    });
    // Smallest section first; where two cover the same lines, the longer path is further in.
    const depth = (n) => n.row.cells[0].textContent.split(".").length;
    notes.sort((a, b) => a.end - a.start - (b.end - b.start) || depth(b) - depth(a));
    const around = (i) => notes.filter((n) => n.start <= i && i <= n.end);

    const tip = document.createElement("div");
    tip.className = "json-tip";
    tip.setAttribute("role", "status");
    tip.hidden = true;
    document.body.appendChild(tip);

    let shown = null;
    let pinned = false;

    function show(note, parent) {
      if (note === shown) return;
      shown = note;
      lines.forEach((line, i) => {
        line.classList.toggle("json-in", !!note && note.start <= i && i <= note.end);
        line.classList.toggle("json-around", !!parent && parent.start <= i && i <= parent.end);
      });
      tip.hidden = !note;
      if (!note) return;
      const [path, text, more] = note.row.cells;
      const part = (name, cell) => {
        const div = document.createElement("div");
        div.className = name;
        div.append(...[...cell.childNodes].map((n) => n.cloneNode(true)));
        return div;
      };
      const links = part("json-tip-more", more);
      links.prepend("More: ");
      tip.replaceChildren(part("json-tip-path", path), part("json-tip-text", text), links);
    }

    // Placed on the page, not the screen, so a pinned note scrolls with its section.
    function place(x, y) {
      const gap = 18;
      const { width, height } = tip.getBoundingClientRect();
      const maxX = document.documentElement.clientWidth - width - 8;
      const below = y + gap + height < window.innerHeight - 8;
      tip.style.left = `${window.scrollX + Math.max(8, Math.min(x + gap, maxX))}px`;
      tip.style.top = `${window.scrollY + (below ? y + gap : Math.max(8, y - gap - height))}px`;
    }

    function pin(on) {
      pinned = on;
      tip.classList.toggle("pinned", on);
    }
    function clear() {
      pin(false);
      show(null);
    }
    function at(event) {
      const line = event.target.closest?.("[data-line]");
      return line && code.contains(line) ? around(lines.indexOf(line)) : [];
    }

    function onMove(event) {
      if (pinned || event.pointerType === "touch") return;
      const [note = null, parent] = at(event);
      show(note, parent);
      if (note) place(event.clientX, event.clientY);
    }
    function onLeave(event) {
      if (!pinned && event.pointerType !== "touch") show(null);
    }
    function onClick(event) {
      if (tip.contains(event.target)) return;
      const [note, parent] = at(event);
      if (!note) return clear();
      if (!getSelection().isCollapsed) return; // the reader is selecting text
      if (pinned && note === shown) return clear();
      pin(true);
      show(note, parent);
      place(event.clientX, event.clientY);
    }
    function onKey(event) {
      if (event.key === "Escape") clear();
    }
    // Scrolling puts another line under the pointer, so a note that isn't pinned closes.
    function onScroll() {
      if (!pinned) show(null);
    }

    code.addEventListener("pointermove", onMove);
    code.addEventListener("pointerleave", onLeave);
    document.addEventListener("click", onClick);
    document.addEventListener("keydown", onKey);
    document.addEventListener("scroll", onScroll, true);
    window.addCleanup(() => {
      code.removeEventListener("pointermove", onMove);
      code.removeEventListener("pointerleave", onLeave);
      document.removeEventListener("click", onClick);
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("scroll", onScroll, true);
      tip.remove();
    });
  }
  document.addEventListener("nav", setup);
})();
