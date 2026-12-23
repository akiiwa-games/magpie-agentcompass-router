/**
 * Computes the AgentCompass user-score overlay grid (fixtures/gen_overlay_parity.py) with the JS port: for each user-score
 * document, every model's cells (value, value per effort, status, and per facet the measured efforts, `operating_point_floor` and
 * what it `follows`), its scores, its manual targets and the applied note at every effort must be those of
 * `axis_scores.five_axis_overlay` at the pinned commit (numbers to 1e-9). The fixture is generated, never edited by hand.
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { scoredModels } from "../src/axis-scores.js";
import { EFFORTS, appliedNote, appliedScores, validateScores } from "../src/user-scores.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "agentcompass-overlay-parity.json"), "utf8"));
const PIN = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "agentcompass-pin.json"), "utf8"));
const FACET_KEYS = ["value", "by_effort", "status", "measured_efforts", "operating_point_floor", "follows"];
const orNull = (v) => (v === undefined ? null : v);

function record(info) {
  const fa = info.five_axis;
  const categories = {};
  for (const [cat, cell] of Object.entries(fa.categories || {})) {
    categories[cat] = {
      value: orNull(cell.value),
      by_effort: orNull(cell.by_effort),
      status: orNull(cell.status),
      facets: Object.fromEntries(
        Object.entries(cell.facets || {}).map(([f, fc]) => [f, Object.fromEntries(FACET_KEYS.map((k) => [k, orNull(fc[k])]))]),
      ),
    };
  }
  const notes = {};
  for (const effort of FIXTURE.note_efforts) {
    const note = appliedNote(appliedScores(fa, effort), effort);
    if (note !== null) notes[effort === null ? "null" : effort] = note;
  }
  return { categories, scores: orNull(fa.scores), manual: Object.keys(fa.manual_scores || {}).sort(), notes };
}

/** The paths where `js` and `py` differ: numbers to 1e-9, everything else exactly; key order is not compared. */
function differences(js, py, at = "", out = []) {
  if (out.length >= 5) return out;
  if (typeof js === "number" && typeof py === "number") {
    if (Math.abs(js - py) > 1e-9) out.push(`${at}: ${js} != ${py}`);
  } else if (Array.isArray(js) && Array.isArray(py)) {
    if (js.length !== py.length) out.push(`${at}: [${js}] != [${py}]`);
    else js.forEach((v, i) => differences(v, py[i], `${at}[${i}]`, out));
  } else if (js && py && typeof js === "object" && typeof py === "object" && !Array.isArray(js) && !Array.isArray(py)) {
    for (const k of new Set([...Object.keys(js), ...Object.keys(py)])) differences(orNull(js[k]), orNull(py[k]), `${at}.${k}`, out);
  } else if (js !== py) {
    out.push(`${at}: ${JSON.stringify(js)} != ${JSON.stringify(py)}`);
  }
  return out;
}

test("the overlay grid comes from the pinned AgentCompass commit and holds the cases it is for", () => {
  assert.equal(FIXTURE.source.commit, process.env.MAGPIE_AGENTCOMPASS_COMMIT || PIN.commit);
  assert.deepEqual(FIXTURE.note_efforts, [...EFFORTS, null]);
  const records = [Object.values(FIXTURE.baseline), ...Object.values(FIXTURE.changed).map(Object.values)].flat();
  const facets = records.flatMap((r) => Object.values(r.categories).flatMap((c) => Object.values(c.facets)));
  const binds = new Set(facets.flatMap((fc) => Object.values(fc.operating_point_floor?.binds_by_effort || {})));
  assert.deepEqual([...binds].sort(), ["base", "score"], "an operating point that binds and one that does not");
  assert.ok(facets.some((fc) => fc.follows), "a facet derived from a larger row");
  assert.ok(facets.some((fc) => fc.follows?.planner && fc.follows?.implementer), "a between facet follows its two bases at their effective curves");
  for (const effort of ["none", "minimal", "ultra", "null"]) assert.ok(records.some((r) => effort in r.notes), `a note at ${effort}`);
  const schema3 = FIXTURE.documents.schema_3;
  assert.equal(schema3.schema_version, 3);
  assert.ok(Object.keys(FIXTURE.upgraded.schema_3).length < Object.keys(schema3.scores).length, "two names land on one row");
  assert.ok(Object.keys(FIXTURE.upgraded.schema_3).includes("no-such-model"), "a name with no row is kept");
});

for (const [name, raw] of Object.entries(FIXTURE.documents)) {
  test(`user-score document ${name}: the overlay and the applied notes are axis_scores.five_axis_overlay's`, () => {
    if (raw !== null) assert.deepEqual(differences(validateScores(raw, "user"), FIXTURE.upgraded[name], "upgraded"), []);
    const models = scoredModels({ userScores: raw });
    assert.deepEqual(Object.keys(models).sort(), Object.keys(FIXTURE.baseline).sort());
    const expected = name === "none" ? {} : FIXTURE.changed[name];
    const found = [];
    for (const [model, info] of Object.entries(models)) {
      found.push(...differences(record(info), expected[model] || FIXTURE.baseline[model], model));
      if (found.length >= 5) break;
    }
    assert.deepEqual(found, []);
  });
}
