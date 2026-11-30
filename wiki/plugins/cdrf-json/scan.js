// Splits CDRF JSON into coloured tokens and finds which lines each value covers.
// Most of the wiki's blocks are fragments ("ports": {…}), so nothing here needs valid JSON.
import { readFileSync } from "node:fs";

const schema = JSON.parse(
  readFileSync(new URL("../../../src/cdrf/schema/cdrf.schema.json", import.meta.url), "utf8"),
);

// The format's own field names, and the fixed words its values may be ("revolute", "child").
export const FIELDS = new Set();
const WORDS = new Set();
(function collect(node) {
  if (!node || typeof node !== "object") return;
  if (!Array.isArray(node)) {
    if (node.properties) Object.keys(node.properties).forEach((k) => FIELDS.add(k));
    if (Array.isArray(node.enum)) node.enum.forEach((w) => WORDS.add(w));
    if (typeof node.const === "string") WORDS.add(node.const);
  }
  Object.values(node).forEach(collect);
})(schema);

// Fields whose keys are names the author picked. In NESTED ones, the keys a level down are names too.
const NAMED = new Set(
  ("parameters materials node_types edge_types hyperedge_types features ports sites drives values groups members " +
    "imports assets config nodes edges hyperedges shared user_features").split(" "),
);
const NESTED = new Set(["shared", "user_features"]);

// Fields whose string values point at something named elsewhere in the file.
const REFS = new Set(
  ("type parent child parent_port child_port material node_type node edge member members site wrap crank slider " +
    "torso collides_with exclude").split(" "),
);
const EXPRS = new Set(["expr", "where"]);

const TOKEN = /"(?:[^"\\]|\\.)*"|-?\d[\d.eE+-]*|\b(?:true|false|null)\b|[{}[\],:]|\s+|[^\s"{}[\],:]+/g;

/**
 * @returns {{ tokens: {text: string, kind: string}[], ranges: Map<string, [number, number]> }}
 * `ranges` maps each path (space.node_types.Knee) to its first and last line, from 0. "" is the whole text.
 */
export function scan(text) {
  const raw = [...text.matchAll(TOKEN)].map((m) => ({ text: m[0], line: 0 }));
  let line = 0;
  for (const t of raw) {
    t.line = line;
    line += t.text.split("\n").length - 1;
  }
  const solid = raw.filter((t) => t.text.trim());
  const tokens = new Map(raw.map((t) => [t, "punct"]));
  const ranges = new Map([["", [0, line]]]);

  // Each frame is one open { or [. A fragment starts inside an object with no key of its own.
  const stack = [{ open: "{", path: [], field: null, names: 0, key: null }];
  const top = () => stack[stack.length - 1];
  const here = (f) => (f.open === "[" ? [...f.path, String(f.index)] : f.key ? [...f.path, f.key.text] : f.path);
  const close = (f, endLine) => {
    if (f.key) ranges.set(here(f).join("."), [f.key.line, endLine]);
    f.key = null;
  };

  solid.forEach((t, i) => {
    const f = top();
    const next = solid[i + 1]?.text;
    const c = t.text;
    if (c === "{" || c === "[") {
      const path = here(f);
      if (f.open === "[") f.key = { text: String(f.index), line: t.line };
      // A list's items belong to the same field as the list; only an object starts a new one.
      const field = f.open === "[" ? f.field : f.key?.isName ? null : (f.key?.text ?? null);
      let names = 0;
      if (c === "{" && f.open === "{") {
        if (f.key && !f.key.isName && NAMED.has(f.key.text)) names = NESTED.has(f.key.text) ? 2 : 1;
        else if (f.names > 1) names = f.names - 1;
      }
      stack.push({ open: c, path, field, names, key: null, index: 0 });
    } else if (c === "}" || c === "]") {
      if (stack.length > 1) stack.pop();
      close(top(), t.line);
    } else if (c === ",") {
      f.key = null;
      f.index++;
    } else if (c[0] === '"' && next === ":" && f.open === "{") {
      const key = c.slice(1, -1);
      const isName = f.names > 0 || (stack.length === 1 && !FIELDS.has(key) && !NAMED.has(key) && key !== "cdrf");
      f.key = { text: key, line: t.line, isName };
      const after = solid[i + 2]?.text;
      const inner = solid[i + 3]?.text ?? "";
      const section = after === "{" || (after === "[" && /^[{[…]/.test(inner));
      tokens.set(t, isName ? "name" : section ? "section" : "field");
    } else if (c !== ":") {
      const key = f.open === "[" ? f.field : f.key && !f.key.isName ? f.key.text : f.key ? f.field : null;
      if (c[0] === '"') {
        const value = c.slice(1, -1);
        if (EXPRS.has(key) || /^(re:|@)/.test(value)) tokens.set(t, "expr");
        else if (REFS.has(key) && !WORDS.has(value)) tokens.set(t, "name");
        else tokens.set(t, "string");
      } else if (/^(-?\d|true$|false$|null$)/.test(c)) tokens.set(t, "number");
      if (f.open === "{") close(f, t.line);
    }
  });

  // Pick ${…} out of longer strings, so `"${0.03 * scale}"` is an expression in quotes.
  const out = [];
  for (const t of raw) {
    const kind = tokens.get(t);
    if (kind !== "string") out.push({ text: t.text, kind });
    else
      for (const part of t.text.split(/(\$\{[^}]*\})/))
        if (part) out.push({ text: part, kind: part.startsWith("${") ? "expr" : "string" });
  }
  return { tokens: out, ranges };
}
