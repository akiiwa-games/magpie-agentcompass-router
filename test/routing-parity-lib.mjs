/**
 * Routes a row of the AgentCompass parity grid (fixtures/gen_routing_parity.py) with the JS port and names why it differs.
 */
import { rankCandidates } from "../src/allocator.js";
import { DIRECT_SOURCES, FAMILIES, MODELS, MODEL_ALIASES, PROVIDER_NAMES, canonicalModel, healthKey, magpieOptions, providerNamesOf, resolveListed, resolveModel, rowKey } from "../src/catalog.js";
import { applicableWindows } from "../src/quota-pools.js";
import { resolveModelKey } from "../src/user-scores.js";

export function routeRow(fixture, row) {
  const [poolRef, subset, profileIndex, pin] = row;
  const models = poolRef < fixture.spellings.length ? [fixture.spellings[poolRef]] : fixture.pools[poolRef - fixture.spellings.length];
  const efforts = fixture.effort_subsets[subset];
  const candidateModels = models.flatMap((model) =>
    efforts.map((effort) => ({ id: `${model}:${effort}`, provider: fixture.providers[model], model, effort })),
  );
  const options = { candidateModels, now: Date.parse(fixture.now) };
  const mode = fixture.pin_modes[pin];
  if (mode === "model") options.constraintModel = models[0];
  if (mode === "model+effort") Object.assign(options, { constraintModel: models[0], constraintEffort: efforts[0] });
  if (mode === "model:effort") options.constraintModel = `${models[0]}:${efforts[0]}`;
  const ranked = rankCandidates(fixture.profiles[profileIndex], options);
  const top = ranked.selected;
  return { models, efforts, mode, ranked, result: top ? [top.model, top.effort ?? null, top.score] : null };
}

export const SCORE_TOLERANCE = 1e-9;

export const REASONS = {
  tie: "tie: the same score on both sides; each keeps its pool's order, and AgentCompass walks its rows by account",
  familyPin: "listed: a pin names its own model's rows, a family row being another model (contract R1); AgentCompass at this commit lets the family row answer to it",
};

/**
 * `reason: null` when both sides route alike (same model and effort, scores within `SCORE_TOLERANCE`); otherwise why the row
 * may differ, or `"unexplained"`.
 */
export function classifyRow(fixture, row) {
  const py = row[4];
  const { models, mode, ranked, result: js } = routeRow(fixture, row);
  const same = py && js ? py[0] === js[0] && (py[1] ?? null) === js[1] : !py && !js;
  if (same) {
    if (py && Math.abs(py[2] - js[2]) > SCORE_TOLERANCE) return { reason: "unexplained", js, py, ranked, why: "score" };
    return { reason: null, js, py, ranked };
  }
  let reason = "unexplained";
  const pyRow = py && ranked.allCandidates.find((c) => c.eligible && c.model === py[0] && (c.effort ?? null) === (py[1] ?? null));
  // A pin on models[0], and the other side went to a family row of it.
  if (mode !== "none" && py && py[0] !== models[0] && !DIRECT_SOURCES.includes(resolveModel(py[0]).source) && healthKey(py[0]) !== healthKey(models[0]) && rowKey(py[0]) !== rowKey(models[0])) reason = REASONS.familyPin;
  else if (js && pyRow && Math.abs(pyRow.score - js[2]) < SCORE_TOLERANCE) reason = REASONS.tie;
  return { reason, js, py, ranked };
}

/**
 * A row of the bare-name grid: every catalog model as a bare pool entry on one provider (no effort in the entry). What the
 * provider offers is `account_fleet.dispatch_allowed_efforts`'s: its table's efforts for a listed model, none for a model a
 * table does not list, the efforts the data times for a provider with no table.
 */
export function routeBareRow(fixture, row) {
  const [caseIndex, profileIndex, pinModel] = row;
  const provider = fixture.bare_providers[caseIndex];
  const options = { candidateModels: fixture.bare_models.map((model) => ({ id: model, provider, model })), now: Date.parse(fixture.now) };
  if (pinModel) options.constraintModel = pinModel;
  const ranked = rankCandidates(fixture.profiles[profileIndex], options);
  const top = ranked.selected;
  return { ranked, result: top ? [top.model, top.effort ?? null, top.score] : null };
}

export function classifyBareRow(fixture, row) {
  const py = row[3];
  const { result: js } = routeBareRow(fixture, row);
  const same = py && js ? py[0] === js[0] && (py[1] ?? null) === js[1] && Math.abs(py[2] - js[2]) <= SCORE_TOLERANCE : !py && !js;
  return { same, js, py };
}

/**
 * A case of the resolution grid: `[key, source, provider, effort, bare]` of `resolveModel` on `endpoints` against `table`; on the
 * shipped table also `rowKey`, `canonicalModel` on the endpoints and the row a score keyed by the name lands on. A refusal is
 * `["!<error>"]`.
 */
/**
 * A Magpie list id as the port reads it: under the table the Magpie adapter gives (`magpieOptions`), with no host, and the model
 * part on an account of another host whose provider id is the preset's; each `[key, source, provider, effort, bare]`.
 */
export function hostRow(name) {
  const fields = (r) => [r.key, r.source, r.provider, r.effort, r.bare];
  const magpie = providerNamesOf(magpieOptions({}).catalog);
  const at = name.indexOf("/");
  return [
    fields(resolveListed(name, MODELS, MODEL_ALIASES, FAMILIES, magpie)),
    fields(resolveListed(name, MODELS, MODEL_ALIASES, FAMILIES, PROVIDER_NAMES)),
    fields(resolveModel(name.slice(at + 1), MODELS, MODEL_ALIASES, FAMILIES, PROVIDER_NAMES, [name.slice(0, at)])),
  ];
}

/** The windows a row key binds, the key matched as it is (`applicableWindows` with the key as the resolved name). */
export const windowRow = (key, spec) => applicableWindows(spec, key, { windows: [] }, null, key).map(([wid]) => wid);

/**
 * A named model over a pool of several providers: each bundle a pool entry with its id, provider and flags (`served` for the
 * endpoints a derived bundle read its name on, `presets` for the Magpie preset ids it is listed under), the filtered one marked
 * unavailable when that is the filter. `[result, named ids]`.
 */
export function routePinRow(fixture, row) {
  const [poolName, filter, target, order, pin] = row;
  let pool = fixture.pin_pools[poolName].map((b) => {
    const { _served, _presets, ...rest } = b;
    const entry = { ...rest, ...(_served ? { served: _served } : {}), ...(_presets ? { presets: _presets } : {}) };
    if (b.id !== target) return entry;
    if (filter === "disabled") entry.disabled = true;
    if (filter === "discovery_unavailable") entry.discovery_unavailable = "model not detected by discovery for 7+ days";
    if (filter === "other_effort") Object.assign(entry, { effort: "low", efforts: ["low"] });
    return entry;
  });
  if (order === 1) pool = [...pool].reverse();
  const ranked = rankCandidates(fixture.profiles[fixture.pin_profile], {
    candidateModels: pool,
    now: Date.parse(fixture.now),
    constraintModel: pin,
    ...(filter === "unavailable" ? { unavailable: [target] } : {}),
  });
  const top = ranked.selected;
  const named = ranked.allCandidates.filter((c) => !c.excluded.includes("explicit model constraint")).map((c) => c.id).sort();
  return [top ? [top.model, top.effort ?? null, top.score] : null, named];
}

export function resolutionRow(table, shipped, name, endpoints) {
  let r;
  try {
    r = resolveModel(name, MODELS, MODEL_ALIASES, FAMILIES, table, endpoints);
  } catch (err) {
    return [`!${err.name}`];
  }
  const out = [r.key, r.source, r.provider, r.effort, r.bare];
  if (shipped) out.push(rowKey(name), canonicalModel(name, MODEL_ALIASES, MODELS, FAMILIES, endpoints), resolveModelKey(name, MODELS, MODEL_ALIASES));
  return out;
}
