/**
 * Routes the AgentCompass parity grid (fixtures/gen_routing_parity.py) with the JS port. Both sides must pick the same model and
 * effort with the same score (to 1e-9), and a row where they do not must have a reason in `REASONS`. The committed fixture is a
 * sample; point MAGPIE_ROUTING_PARITY_FIXTURE at a whole grid for the local report.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { classifyBareRow, classifyRow, resolutionRow } from "./routing-parity-lib.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE = JSON.parse(
  fs.readFileSync(process.env.MAGPIE_ROUTING_PARITY_FIXTURE || path.join(HERE, "fixtures", "agentcompass-routing-parity.json"), "utf8"),
);
const PIN = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "agentcompass-pin.json"), "utf8"));

test("the parity grid comes from the pinned AgentCompass commit", () => {
  assert.equal(FIXTURE.source.commit, process.env.MAGPIE_AGENTCOMPASS_COMMIT || PIN.commit);
  assert.ok(FIXTURE.rows.length > 1000);
});

test("every difference from allocator.py on the parity grid has a named reason, and equal winners score equal", (t) => {
  const byReason = new Map();
  const unexplained = [];
  for (const row of FIXTURE.rows) {
    const { reason, js, py } = classifyRow(FIXTURE, row);
    if (!reason) continue;
    byReason.set(reason, (byReason.get(reason) || 0) + 1);
    if (reason === "unexplained") unexplained.push({ row, js, py });
  }
  const differing = [...byReason.values()].reduce((sum, n) => sum + n, 0);
  const same = FIXTURE.rows.length - differing;
  t.diagnostic(`${same} of ${FIXTURE.rows.length} rows alike (${((100 * same) / FIXTURE.rows.length).toFixed(2)}%)`);
  for (const [reason, count] of [...byReason].sort((a, b) => b[1] - a[1])) t.diagnostic(`${count}: ${reason}`);
  assert.deepEqual(unexplained.slice(0, 5), []);
});

test("bare pool entries on a provider offer what account_fleet.dispatch_allowed_efforts offers, and score as allocator.plan does", () => {
  assert.ok(FIXTURE.bare_rows.length > 100);
  const offTable = new Set();
  const different = [];
  for (const row of FIXTURE.bare_rows) {
    const { same, js, py } = classifyBareRow(FIXTURE, row);
    if (!same) different.push({ row: row.slice(0, 3), js, py });
    if (py && row[3] && py[1] === null) offTable.add(FIXTURE.bare_providers[row[0]]);
  }
  assert.deepEqual(different.slice(0, 5), []);
  // The case is in the grid: a provider with a table that does not list a model is routed at no effort of the model's own
  assert.ok(offTable.size > 0, "the grid holds a row routed at no effort");
});

test("names resolve as model_resolution.resolve_model resolves them on the endpoints that serve them (provider_names)", () => {
  const different = [];
  const sources = new Set();
  for (const [table, name, endpoints, py] of FIXTURE.resolution) {
    const js = resolutionRow(FIXTURE.provider_tables[table], table === "shipped", name, endpoints);
    if (py[0]?.startsWith?.("!") ? !js[0]?.startsWith?.("!") : JSON.stringify(js) !== JSON.stringify(py)) different.push({ table, name, endpoints, js, py });
    if (!py[0]?.startsWith?.("!")) sources.add(py[1]);
  }
  assert.deepEqual(different.slice(0, 5), []);
  // The grid reaches every way a declaration decides: a provider's row, a maker's default, no row there (both statuses), and
  // providers that disagree.
  for (const source of ["provider", "default", "retired", "other_weights", "conflict", "exact", "alias"]) assert.ok(sources.has(source), source);
});
