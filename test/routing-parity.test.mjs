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

import { SCORE_TOLERANCE, classifyBareRow, classifyRow, holdRow, hostRow, refusalRow, resolutionRow, routePinRow, seatRow, windowRow } from "./routing-parity-lib.mjs";
import { modelPinProblem, pinGiven } from "../src/catalog.js";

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

test("a Magpie list id reads its preset's catalogs (host_providers.magpie) only under the Magpie adapter", () => {
  assert.ok(FIXTURE.host_rows.length > 0);
  const different = [];
  let expanded = 0;
  for (const [name, served, ...py] of FIXTURE.host_rows) {
    const js = hostRow(name);
    if (JSON.stringify(js) !== JSON.stringify(py)) different.push({ name, js, py });
    if (served.length !== 1 || served[0] !== name.split("/")[0]) expanded += 1;
  }
  assert.deepEqual(different.slice(0, 5), []);
  assert.ok(expanded > 0, "the grid holds a preset the table maps");
});

test("a row key that is also a declared name binds its own row's windows, never read again as a name", () => {
  assert.ok(FIXTURE.window_rows.length > 0);
  for (const [key, spec, py] of FIXTURE.window_rows) assert.deepEqual(windowRow(key, spec), py, key);
});

test("a named model names the bundles allocator.plan names over a pool of several providers, filtered or not, in both orders", () => {
  assert.ok(FIXTURE.pin_rows.length > 100);
  const different = [];
  for (const row of FIXTURE.pin_rows) {
    const [jsResult, jsNamed] = routePinRow(FIXTURE, row);
    const [py, pyNamed] = row.slice(5);
    const same = py && jsResult
      ? py[0] === jsResult[0] && (py[1] ?? null) === jsResult[1] && Math.abs(py[2] - jsResult[2]) <= SCORE_TOLERANCE
      : !py && !jsResult;
    if (!same || JSON.stringify(jsNamed) !== JSON.stringify(pyNamed)) different.push({ row: row.slice(0, 5), js: [jsResult, jsNamed], py: [py, pyNamed] });
  }
  assert.deepEqual(different.slice(0, 5), []);
});

test("a value is a pin, and a malformed one is refused with the sentence model_resolution.model_pin_problem writes (the fuzz corpus included)", () => {
  assert.ok(FIXTURE.pin_names.length > 100);
  assert.ok(FIXTURE.pin_names.some(([, , bad]) => bad) && FIXTURE.pin_names.some(([, , bad]) => !bad));
  const different = [];
  for (const [name, given, problem] of FIXTURE.pin_names) {
    const js = [pinGiven(name), modelPinProblem(name)];
    if (js[0] !== given || js[1] !== problem) different.push({ name, js, py: [given, problem] });
  }
  assert.deepEqual(different.slice(0, 5), []);
});

test("a malformed constraints.model or constraints.bundle is refused as allocator.plan refuses it, before any routing", () => {
  assert.ok(FIXTURE.pin_refusals.some(([, field, refusal]) => field === "bundle" && refusal));
  const different = [];
  for (const row of FIXTURE.pin_refusals) {
    const js = refusalRow(FIXTURE, row);
    if (js !== row[2]) different.push({ row: row.slice(0, 2), js, py: row[2] });
  }
  assert.deepEqual(different.slice(0, 5), []);
});

test("a held session stays held under a pin exactly when allocator.plan keeps the chain's worker (not pin_moved) and it can run, and a malformed pin holds nothing", () => {
  assert.ok(FIXTURE.hold_rows.length > 50);
  assert.ok(FIXTURE.hold_rows.some(([, , , kept]) => kept === true) && FIXTURE.hold_rows.some(([, , , kept]) => kept === false));
  const different = [];
  for (const row of FIXTURE.hold_rows) {
    const py = row[3];
    const js = holdRow(FIXTURE, row);
    if (typeof py === "string" ? js !== false || modelPinProblem(row[2]) === null : js !== py) different.push({ row: row.slice(0, 3), js, py });
  }
  assert.deepEqual(different.slice(0, 5), []);
});

test("an account id as the prefix names that account only, as account_fleet names it (Magpie's seat name), the provider every account of it", () => {
  assert.ok(FIXTURE.seat_rows.length > 20);
  const different = [];
  for (const row of FIXTURE.seat_rows) {
    const [py, pyNamed] = row.slice(2);
    const [js, jsNamed] = seatRow(FIXTURE, row);
    if (JSON.stringify([js, jsNamed]) !== JSON.stringify([py, pyNamed])) different.push({ row: row.slice(0, 2), js: [js, jsNamed], py: [py, pyNamed] });
  }
  assert.deepEqual(different.slice(0, 5), []);
});
