// Run with: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { knownRuns, surface } from "./waterPath.js";

const row = (month, water_ha) => ({ month, water_ha, source: water_ha === null ? null : "photo" });

test("the chart breaks at unknown months and at years never downloaded", () => {
  const rows = [row("2020-10", 5), row("2020-11", null), row("2020-12", 5), row("2023-01", 5), row("2023-02", 5)];
  assert.deepEqual(knownRuns(rows), [[0, 0], [2, 2], [3, 4]]);
  assert.deepEqual(knownRuns([row("2020-12", 5), row("2021-01", 5)]), [[0, 1]]);
  assert.deepEqual(knownRuns([]), []);
});

test("a month on its own is one month wide, and empty is at the bottom", () => {
  assert.equal(surface([row("2020-01", 50)], [0, 0], 100), "M0 50L0.5 50L1 50");
  assert.equal(surface([row("2020-01", 0), row("2020-02", 100)], [0, 1], 100), "M0 100L0.5 100L1.5 0L2 0");
});
