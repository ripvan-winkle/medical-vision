import { expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { URL } from "node:url";
const css = readFileSync(new URL("./sample-learning.css", import.meta.url), "utf8");

it("gives the learning concept a wrapping basis more specific than the global row rule", () => {
  // Global UI rules use .evidence-detail-row .evidence-concept (0,2,0).
  // Keep this at (0,3,0), including when global CSS loads after this module.
  expect(css).toMatch(/\.evidence-detail-row\.evidence-learning-row\s+\.evidence-concept\s*\{[^}]*flex:\s*1 1 12rem;/);
  expect(css).toMatch(/\.evidence-detail-row\.evidence-learning-row\s*\{[^}]*flex-wrap:\s*wrap;/);
  expect(css).toMatch(/\.evidence-learning-row\s+\.evidence-actions\s*\{[^}]*flex-wrap:\s*wrap;/);
});
