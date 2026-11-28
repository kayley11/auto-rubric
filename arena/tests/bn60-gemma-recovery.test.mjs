import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import test from "node:test";

const root = new URL("../", import.meta.url);
const read = (path) => JSON.parse(readFileSync(new URL(path, root), "utf8"));
const prefix = "study-data/bn60-gemma-retry-20261128/";

test("the BN60 recovery retains exact frozen inputs and returned answer text", () => {
  const frozen = read(prefix + "FROZEN.json");
  for (const [path, expected] of Object.entries(frozen)) {
    assert.equal(createHash("sha256").update(readFileSync(new URL(prefix + path, root))).digest("hex"), expected);
  }
  const answer = read(prefix + "answers/BN60__gemma4-google.json");
  const call = read(prefix + answer.call_file);
  const candidate = call.response.candidates[0];
  assert.equal(candidate.finishReason, "STOP");
  assert.equal(call.response.modelVersion, "gemma-4-31b-it");
  const text = candidate.content.parts.filter((p) => !p.thought).map((p) => p.text || "").join("");
  assert.equal(text, answer.final_answer);
  assert.equal(createHash("sha256").update(text).digest("hex"), answer.answer_text_sha256);
  assert.equal(answer.word_count.words, 465);
  assert.equal(answer.word_count.within_range, true);
});

test("the recovered packet preserves the case, other models and historical fragment", () => {
  const current = read("public/bmj-week-results/BN60.json");
  const previous = read("public/bmj-week-results/history/BN60-before-gemma-retry-20261128.json");
  assert.equal(current.initial_facts, previous.initial_facts);
  assert.equal(current.task, previous.task);
  assert.deepEqual(current.models.filter((m) => m.id !== "gemma4-google"), previous.models.filter((m) => m.id !== "gemma4-google"));
  const model = current.models.find((m) => m.id === "gemma4-google");
  assert.equal(model.answer_status, "complete");
  assert.equal(previous.models.find((m) => m.id === "gemma4-google").answer_status, "truncated");
  const fragment = read(prefix + "history/original-fragment/answers/BN60__gemma4-google.json");
  assert.equal(fragment.final_answer, previous.models.find((m) => m.id === "gemma4-google").answer);
  assert.equal(model.scores.length, 22);
  assert.equal(model.scores.filter((s) => s.status === "complete").length, 19);
  assert.equal(model.scores.filter((s) => s.status === "not_applicable").length, 3);
  assert.equal(current.clinical_status, "awaiting confirmation");
  assert.equal(current.requirements_status, "awaiting confirmation");
});

test("batch membership covers each case once and keeps source counts explicit", () => {
  const membership = JSON.parse(readFileSync(new URL("../../label-studio/config/case_batch_membership.json", import.meta.url), "utf8"));
  const cases = membership.batches.flatMap((b) => b.case_ids);
  assert.equal(cases.length, 158);
  assert.equal(new Set(cases).size, 158);
  assert.deepEqual(membership.batches.map((b) => b.case_count), [...Array(15).fill(10), 8]);
  assert.equal(membership.batches.reduce((n, b) => n + b.answer_count, 0), 923);
  assert.ok(membership.batches.find((b) => b.id === "09").case_ids.includes("BN60"));
});
