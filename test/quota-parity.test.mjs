/**
 * Routes the quota grid (fixtures/gen_quota_parity.py) with the JS port. Both sides get the same quota readings (here as a
 * Magpie snapshot), pool, profile and pins; the choice, the order, every exclusion with its reason, the waits and the cost
 * components must be `allocator.plan`'s, numbers within `TOLERANCE`.
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { rankCandidates } from "../src/allocator.js";
import { compareOrder } from "../src/candidate-ranking.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE = JSON.parse(
  fs.readFileSync(process.env.MAGPIE_QUOTA_PARITY_FIXTURE || path.join(HERE, "fixtures", "agentcompass-quota-parity.json"), "utf8"),
);
const PIN = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "agentcompass-pin.json"), "utf8"));
const TOLERANCE = 1e-7;
const HOUR_MS = 3600000;

/** The names Magpie gives the windows of the grid; every other id is its own name. */
const MAGPIE_NAMES = { five_hour: "5 hours", seven_day: "7 days", usage: "7 days", weekly_fable: "7 days · Fable" };

function snapshotOf(accounts) {
  const now = Date.parse(FIXTURE.now);
  const at = (hours) => (hours === null || hours === undefined ? {} : { resetsAt: new Date(now + hours * HOUR_MS).toISOString() });
  const reading = (r) => ({ ...(r.used === null || r.used === undefined ? {} : { used: r.used }), ...at(r.reset_hours) });
  return Object.fromEntries(
    accounts.map((a) => [
      a.key,
      {
        provider: a.family,
        name: a.key.slice(a.key.indexOf("/") + 1),
        kind: a.kind || "subscription",
        ...(a.plan ? { plan: a.plan } : {}),
        ...(a.expires_hours === undefined ? {} : { expires_at: new Date(now + a.expires_hours * HOUR_MS).toISOString() }),
        ...(a.kind === "balance" ? { balance: { amount: a.balance } } : {}),
        windows: a.windows.map((w) => ({
          name: MAGPIE_NAMES[w.id] || w.id,
          ...(w.members ? { members: w.members.map(reading) } : reading(w)),
          ...(w.accounts ? { accounts: w.accounts } : {}),
        })),
      },
    ]),
  );
}

export function routeQuotaRow(row) {
  const o = row.options;
  const profile = FIXTURE.profiles[row.profile];
  const input = {
    profile,
    expected_hours: profile.expected_hours,
    ...(o.can_wait_hours === undefined ? {} : { can_wait_hours: o.can_wait_hours }),
    ...(o.worker ? { chain: { coupling: "high", worker: { bundle: o.worker } } } : {}),
    ...(o.bundle ? { pinned_bundle: o.bundle } : {}),
  };
  const ranked = rankCandidates(input, {
    candidateModels: row.pool.flatMap((model) => FIXTURE.efforts.map((effort) => ({ model, effort }))),
    quotas: snapshotOf(row.accounts),
    now: Date.parse(FIXTURE.now),
    ...(o.model ? { constraintModel: o.model } : {}),
    ...(o.effort ? { constraintEffort: o.effort } : {}),
    ...(o.metered_ok ? { meteredOk: true } : {}),
  });
  return ranked;
}

const num = (v) => (v === undefined || v === Number.POSITIVE_INFINITY ? null : v);

function viewOf(c) {
  const k = c.components;
  return {
    id: c.id,
    excluded: c.excluded,
    score: num(c.score),
    cost: num(k.opportunity_cost),
    pace_slack: num(k.pace_slack),
    quota_price: num(k.quota_price),
    need_probability: num(k.need_probability),
    need_probability_end: num(k.need_probability_end),
    earliest_reset_hours: num(k.earliest_reset_hours),
    fit: num(k.fit),
    continuity: num(k.continuity),
    available_in_hours: num(c.available_in_hours),
    waiting_on: num(c.waiting_on),
    wait_reasons: c.wait_reasons || null,
    full_capacity_short: Object.keys(c.full_capacity_short || {}).sort(),
    capacity_warning: c.capacity_warning || null,
    data_errors: c.data_errors || null,
    window: c.capacity?.window ?? null,
    priced: c.capacity?.priced ?? null,
    expected_pct: num(c.expected_pct),
    chain_pct: num(c.chain_pct),
    expected_usd: num(c.expected_usd),
    chain_usd: num(c.chain_usd),
    action: c.action ?? null,
  };
}

/** The first path at which `js` differs from `py`, or null; numbers within the tolerance. */
function differs(py, js, at = "") {
  if (typeof py === "number" && typeof js === "number") {
    return Math.abs(py - js) <= TOLERANCE * Math.max(1, Math.abs(py)) ? null : { at, py, js };
  }
  if (py && js && typeof py === "object" && typeof js === "object") {
    for (const key of new Set([...Object.keys(py), ...Object.keys(js)])) {
      const found = differs(py[key] ?? null, js[key] ?? null, `${at}.${key}`);
      if (found) return found;
    }
    return null;
  }
  return py === js ? null : { at, py, js };
}

export function compareQuotaRow(row) {
  const py = row.expected;
  const ranked = routeQuotaRow(row);
  const eligible = ranked.allCandidates.filter((c) => c.eligible).sort(compareOrder);
  const top = ranked.selected?.id ?? ranked.wait_for?.bundle ?? null;
  const js = {
    choice: top,
    order: eligible.map((c) => c.id),
    wait_for: ranked.wait_for ?? null,
    starts_now: ranked.starts_now ?? null,
    better_if_waiting: ranked.better_if_waiting ?? null,
    blocked: ranked.named_pin_block ?? null,
  };
  const out = [];
  for (const key of Object.keys(js)) {
    const found = differs(py[key] ?? null, js[key], key);
    if (found) out.push(found);
  }
  const byId = new Map(ranked.allCandidates.map((c) => [c.id, c]));
  const ids = py.candidates.map((i) => FIXTURE.views[i].id);
  const missing = ids.filter((id) => !byId.has(id));
  const extra = [...byId.keys()].filter((id) => !ids.includes(id));
  if (missing.length || extra.length) out.push({ at: "ids", py: missing, js: extra });
  for (const i of py.candidates) {
    const view = FIXTURE.views[i];
    const c = byId.get(view.id);
    if (!c) continue;
    const found = differs(view, viewOf(c), view.id);
    if (found) out.push(found);
  }
  return out;
}

test("the quota grid comes from the pinned AgentCompass commit and reaches every quota state", () => {
  assert.equal(FIXTURE.source.commit, process.env.MAGPIE_AGENTCOMPASS_COMMIT || PIN.commit);
  assert.ok(FIXTURE.rows.length > 500);
  const reasons = FIXTURE.views.flatMap((v) => v.excluded).join("\n");
  for (const said of ["full capacity", "quota reading unavailable", "weekly quota reading unavailable", "capacity_unknown", "subscription ends before", "metered access", "does not reset", "active reset"]) {
    assert.ok(reasons.includes(said), said);
  }
  assert.ok(FIXTURE.rows.some((r) => r.expected.wait_for) && FIXTURE.rows.some((r) => r.expected.starts_now) && FIXTURE.rows.some((r) => r.expected.better_if_waiting));
});

test("with quota readings the port gives allocator.plan's choice, order, exclusions, waits and costs", (t) => {
  const different = [];
  for (const row of FIXTURE.rows) {
    const found = compareQuotaRow(row);
    if (found.length > 0) different.push({ row: row.name, first: found[0] });
  }
  t.diagnostic(`${FIXTURE.rows.length - different.length} of ${FIXTURE.rows.length} rows alike`);
  assert.deepEqual(different.slice(0, 5), []);
});
