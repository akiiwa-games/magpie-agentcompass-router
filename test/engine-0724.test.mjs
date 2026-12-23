/**
 * Rules of AgentCompass v0.7.14 to v0.7.24 that the port carries, one test each (the parity grids cover the winners).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { rankCandidates, sessionProfile } from "../src/allocator.js";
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
