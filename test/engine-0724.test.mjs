/**
 * Rules of AgentCompass v0.7.14 to v0.7.24 that the port carries, one test each (the parity grids cover the winners).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { rankCandidates, selectBestRoute, sessionProfile } from "../src/allocator.js";
import { fiveAxisContinuityValue } from "../src/axis-scores.js";
import { compareOrder } from "../src/candidate-ranking.js";
import { healthFactor, windowWeight } from "../src/quota-economy.js";
import { isModelQuotaExhausted } from "../src/quota.js";
import { profile } from "./profile.mjs";

const REMOTE_RUNNER = "dot"; // a catalogue row with `excluded_when: local_only`: it runs on a computer of its own

const reasonsOf = (raw, options = {}) => {
  const row = rankCandidates(raw, { candidateModels: [REMOTE_RUNNER, "gpt-6.1-sol:high"], ...options }).allCandidates.find((c) => c.model === REMOTE_RUNNER);
  assert.ok(row, "the remote runner is a candidate of the pool");
  return row.excluded;
};

test("a task whose profile says it needs the repository's files is kept off a runner on a computer of its own, unless files are sent with it", () => {
  const needing = reasonsOf({ profile: profile({ needs_repo_files: true }) });
  assert.ok(needing.some((r) => /needs the repository's files/.test(r)), needing.join(" | "));
  // files sent with the brief reach the runner: the same profile is not excluded for that reason
  const sent = reasonsOf({ profile: profile({ needs_repo_files: true }), needs: { file_transfer: true } });
  assert.equal(sent.some((r) => /needs the repository's files/.test(r)), false, sent.join(" | "));
  // a task that does not need the files keeps the runner
  const plain = reasonsOf({ profile: profile({ needs_repo_files: false }) });
  assert.equal(plain.some((r) => /needs the repository's files/.test(r)), false, plain.join(" | "));
});

test("a held session's profile fallback carries needs_repo_files, so a hold is judged on a valid profile", () => {
  assert.equal(sessionProfile({ profile: { needs_repo_files: true } }).needs_repo_files, true);
  assert.equal(sessionProfile({}).needs_repo_files, false);
});

// ------------------------------------------------------------------------------------------------ the quota economy and the order

test("a window's health factor is (time left / (time left + room))^2, one with no room to spend, and falls as the room grows", () => {
  assert.equal(healthFactor(10, 0), 1);
  assert.ok(Math.abs(healthFactor(10, 5) - (10 / 15) ** 2) < 1e-12, "the squared share of time left");
  assert.ok(healthFactor(10, 30) < healthFactor(10, 5), "more room lowers the factor");
  assert.ok(healthFactor(10, 5) < healthFactor(10, 0));
});

test("a declared window weight scales the quota a model spends; an undeclared weight is one", () => {
  const spec = { quota_weights: { "gemini-4-carbon": { "gemini-5h": 3 }, "gemini-4-neon": { "*": 2 } } };
  assert.equal(windowWeight(spec, "gemini-5h", "gemini-4-carbon"), 3);
  assert.equal(windowWeight(spec, "gemini-weekly", "gemini-4-carbon"), 1, "a window the model declares no weight for");
  assert.equal(windowWeight(spec, "gemini-weekly", "gemini-4-neon"), 2, "the model's wildcard weight");
  assert.equal(windowWeight({}, "gemini-5h", "gemini-4-carbon"), 1);
});

test("continuity is the demand-weighted mean over the categories the task demands", () => {
  const targets = {
    coding: { continuity: 0.6, levels: { 2: { target: 0.5 } } },
    creativity: { continuity: 0.2, levels: { 1: { target: 0.3 } } },
  };
  const value = fiveAxisContinuityValue({ creativity: 0, coding: 2, aesthetics: 0, tool_operation: 0 }, targets);
  assert.ok(Math.abs(value - 0.6) < 1e-12, "only coding is demanded: its continuity");
  const mixed = fiveAxisContinuityValue({ creativity: 1, coding: 2, aesthetics: 0, tool_operation: 0 }, targets);
  assert.ok(Math.abs(mixed - (2 * 0.6 + 1 * 0.2) / 3) < 1e-12, "weighted by the demand levels");
});

const order = (over = {}) => ({
  score: 1,
  available_in_hours: 0,
  duration_hours: 1,
  expected_usd: 1,
  unmetered: false,
  components: { pace_slack: 0, five_axis_level: 0, harness_place: 0 },
  ...over,
});

test("at equal net score the order goes: the sooner start, an unmetered route, the larger pace slack, the faster completion", () => {
  assert.ok(compareOrder(order(), order({ available_in_hours: 2 })) < 0, "a start now before a wait");
  assert.ok(compareOrder(order({ unmetered: true }), order()) < 0, "unmetered before metered");
  const roomy = order({ components: { pace_slack: 0.4, five_axis_level: 0, harness_place: 0 } });
  const tight = order({ components: { pace_slack: 0.1, five_axis_level: 0, harness_place: 0 } });
  assert.ok(compareOrder(roomy, tight) < 0, "more pace slack first");
  assert.ok(compareOrder(order({ duration_hours: 0.5 }), order()) < 0, "faster completion first");
  assert.ok(compareOrder(order({ score: 2 }), order({ available_in_hours: 0, unmetered: true })) < 0, "net score decides before anything");
});

// ------------------------------------------------------------------------------------------------ what the gateway's readings say

const NOW = Date.parse("2026-11-07T00:00:00Z");

test("a bundle the host pins is the only one that runs; a task's own pinned_bundle is the plan's preference", () => {
  const quotas = { "claude/a": { plan: "max", windows: [{ name: "7 days", used: 100, resetHours: 100 }] } };
  const options = { candidateModels: ["claude-opus-5-5:high", "gpt-6.1-sol:high"], quotas, now: NOW };
  const pinned = selectBestRoute(profile(), { ...options, pinnedBundle: "claude-opus-5-5:high" });
  assert.equal(pinned.ok, false, pinned.targetModel);
  const preferred = selectBestRoute({ profile: profile(), pinned_bundle: "claude-opus-5-5:high" }, options);
  assert.equal(preferred.targetModel, "gpt-6.1-sol");
});

test("a failing account's reading with no reset says nothing: it cannot prove the current cycle", () => {
  const quotas = { "antigravity/a": { plan: "ultra5", error: "read failed", last_success_at: new Date(NOW - 3600000).toISOString(), windows: [{ name: "gemini-weekly", used: 0 }, { name: "gemini-5h", used: 0 }] } };
  const [row] = rankCandidates(profile(), { candidateModels: ["gemini-3.8-flash-high"], quotas, now: NOW }).allCandidates;
  assert.ok(row.excluded.some((r) => r.includes("quota reading unavailable")), row.excluded.join(" | "));
});

test("a window whose reset has passed does not break a session hold as used up", () => {
  const reading = (resetHours) => ({ "claude/a": { plan: "max", windows: [{ name: "7 days", used: 100, resetHours }] } });
  assert.equal(isModelQuotaExhausted("claude-opus-5-5", reading(10), undefined, NOW), true);
  assert.equal(isModelQuotaExhausted("claude-opus-5-5", reading(-1), undefined, NOW), false);
});
