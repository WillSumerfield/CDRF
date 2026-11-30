// Quartz transformer. Two jobs, both at build time (colours need no script in the browser):
// 1. recolours every ```json block by what each piece means (scan.js; colours in wiki/styles/custom.scss);
// 2. links a table whose first header is "Path" to the page's JSON block above it. Each row's path becomes a line
//    range, and tooltip.js shows the row when the reader hovers over those lines. "{ }" is the whole file.
import { readFileSync } from "node:fs";
import { scan } from "./scan.js";

const tooltip = readFileSync(new URL("./tooltip.js", import.meta.url), "utf8");

const textOf = (n) => (n.type === "text" ? n.value : (n.children ?? []).map(textOf).join(""));
const el = (tagName, properties, children) => ({ type: "element", tagName, properties, children });
function find(node, test, out = []) {
  if (node.type === "element" && test(node)) out.push(node);
  for (const child of node.children ?? []) find(child, test, out);
  return out;
}
const tags = (node, ...names) => find(node, (n) => names.includes(n.tagName));
const isJson = (n) => n.tagName === "code" && (n.properties?.["data-language"] ?? n.properties?.dataLanguage) === "json";
const isLine = (n) => "data-line" in (n.properties ?? {}) || "dataLine" in (n.properties ?? {});

function colour(code) {
  const lines = find(code, isLine);
  const { tokens, ranges } = scan(lines.map(textOf).join("\n"));
  const rows = [[]];
  for (const { text, kind } of tokens) {
    text.split("\n").forEach((part, i) => {
      if (i) rows.push([]);
      if (part) rows[rows.length - 1].push(el("span", { className: [`j-${kind}`] }, [{ type: "text", value: part }]));
    });
  }
  lines.forEach((line, i) => (line.children = rows[i]));
  return ranges;
}

function addNotes(table, code, ranges, file) {
  for (const row of tags(table, "tr").slice(1)) {
    const cell = tags(row, "td")[0];
    const path = textOf(cell).trim();
    const range = ranges.get(path === "{ }" ? "" : path);
    if (!range) throw new Error(`${file}: "${path}" is in the Path table, but not in the JSON above it`);
    row.properties = { ...row.properties, "data-json-lines": range.join("-") };
    // Let long paths wrap after each dot.
    for (const c of tags(cell, "code"))
      c.children = textOf(c)
        .split(/(?<=\.)/)
        .flatMap((value, i) => [...(i ? [el("wbr", {}, [])] : []), { type: "text", value }]);
  }
  table.properties = { ...table.properties, "data-json-notes": "" };
  code.properties["data-json-noted"] = "";
}

export default function CdrfJson() {
  return {
    name: "CdrfJson",
    htmlPlugins() {
      return [
        () => (tree, vfile) => {
          let last = null;
          for (const node of find(tree, (n) => isJson(n) || n.tagName === "table")) {
            if (node.tagName === "code") last = { code: node, ranges: colour(node) };
            else if (last && textOf(tags(node, "th")[0] ?? node).trim() === "Path")
              addNotes(node, last.code, last.ranges, vfile.path);
          }
        },
      ];
    },
    externalResources() {
      return { js: [{ script: tooltip, loadTime: "afterDOMReady", contentType: "inline" }] };
    },
  };
}
