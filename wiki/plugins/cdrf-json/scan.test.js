import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { scan } from "./scan.js";

const kinds = (text) =>
  Object.fromEntries(
    scan(text)
      .tokens.filter((t) => t.kind !== "punct")
      .map((t) => [t.text, t.kind]),
  );
const walker = readFileSync(new URL("../../../examples/walker.cdrf", import.meta.url), "utf8").trimEnd();

test("names, sections and plain fields differ", () => {
  const k = kinds('"anchor": {"type": "anchor", "values": {"planar": {"joints": [{"type": "prismatic", "axis": [1, 0]}]}}}');
  assert.equal(k['"planar"'], "name");
  assert.equal(k['"joints"'], "section");
  assert.equal(k['"type"'], "field");
  assert.equal(k['"axis"'], "field");
  assert.equal(k['"prismatic"'], "string");
});

test("references, patterns and expressions", () => {
  const k = kinds('"knee_foot": {"parent": "Knee", "child": "@feet", "driver": "child", "xyz": ["${length}", 0]}');
  assert.equal(k['"knee_foot"'], "name");
  assert.equal(k['"Knee"'], "name");
  assert.equal(k['"@feet"'], "expr");
  assert.equal(k['"child"'], "string");
  assert.equal(k["${length}"], "expr");
});

test("shared names are two levels deep", () => {
  const k = kinds('"shared": {"Knee": {"radius": 0.006}}');
  assert.deepEqual(k, { '"shared"': "section", '"Knee"': "name", '"radius"': "name", "0.006": "number" });
});

test("the text survives, fragments included", () => {
  for (const text of [walker, '"a": {…},\n"b": […', "]}"])
    assert.equal(scan(text).tokens.map((t) => t.text).join(""), text);
});

test("ranges match the walker, parsed", () => {
  const { ranges } = scan(walker);
  const lines = walker.split("\n");
  const paths = [];
  (function walk(value, path) {
    if (value === null || typeof value !== "object") return;
    for (const [key, child] of Object.entries(value)) {
      if (!Array.isArray(value)) paths.push([...path, key]);
      walk(child, [...path, key]);
    }
  })(JSON.parse(walker), []);
  for (const path of paths) {
    const [start, end] = ranges.get(path.join("."));
    assert.ok(lines[start].includes(`"${path.at(-1)}"`), path.join("."));
    assert.ok(start <= end && end < lines.length);
  }
  assert.deepEqual(ranges.get(""), [0, lines.length - 1]);
});
