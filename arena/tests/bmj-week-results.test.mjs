import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const root = new URL("../public/", import.meta.url);
const read = (name) => JSON.parse(readFileSync(new URL(name, root), "utf8"));
const index = read("cases/index.json");
const batch = read("bmj-week-results/index.json");
const entries = index.cases.filter((c) => c.group === "bmj-week-20261117");

test("the 23 new cases route to distinct Full-rubric results without replacing the earlier 135", () => {
  assert.equal(index.cases.length, 158);
  assert.equal(entries.length, 23);
  assert.equal(index.cases.filter((c) => c.group !== "bmj-week-20261117").length, 135);
  assert.deepEqual(entries.map((c) => c.id).sort(), Array.from({ length: 23 }, (_, n) => `BN${n + 58}`));
});

test("every configuration has 22 explained assessment positions, unchanged inputs and a valid saved date", () => {
  let answers = 0, assessments = 0;
  for (const entry of entries) {
    const data = read(`bmj-week-results/${entry.id}.json`);
    assert.equal(data.initial_facts, entry.prepared_template.facts);
    assert.equal(data.task, entry.prepared_template.task);
    assert.equal(data.mode, "written-record");
    assert.equal(data.judge, "arc:apex");
    assert.equal(data.criteria.length, 22);
    assert.equal(data.models.length, 6);
    assert.equal(new Set(data.models.map((m) => m.id)).size, 6);
    assert.ok(Number.isFinite(Date.parse(data.updated_at)));
    assert.equal(data.clinical_status, "awaiting confirmation");
    assert.equal(data.requirements_status, "awaiting confirmation");
    assert.equal(data.requirements.length, 2);
    assert.equal(data.rule_version, "overleaf-20261024-retrieved-20261104-full22");
    assert.equal(data.overall_score, undefined);
    const criteria = Object.fromEntries(data.criteria.map((c) => [c.id, c]));
    for (const model of data.models) {
      assert.equal(model.scores.length, 22);
      assert.equal(new Set(model.scores.map((s) => s.item)).size, 22);
      for (const item of model.scores) {
        assert.ok(criteria[item.item]);
        assert.ok(item.reason.trim());
        if (item.status === "complete") {
          assert.ok(Number.isInteger(item.score));
          assert.ok(criteria[item.item].allowed_scores.includes(item.score));
          assert.equal(item.label, String(item.score));
        } else assert.equal(item.score, null);
      }
      if (model.answer_status === "complete") {
        answers++;
        assert.ok(model.answer.trim());
        for (const id of ["D5b", "D6c"]) {
          assert.equal(model.scores.find((s) => s.item === id).status, "not_applicable");
        }
      } else if (model.answer_status === "truncated") {
        assert.ok(model.answer.trim());
        assert.equal(model.provider_finish_reason, "MAX_TOKENS");
        assert.equal(model.scoring_condition, "supplemental_full_rubric_truncated_fragment");
        assert.ok(model.scores.filter((s) => s.status === "complete").every((s) => s.review_flags.some((f) => f.type === "truncated_response_assessment")));
      } else {
        assert.equal(model.answer, "");
        assert.ok(model.failure_reason);
        assert.ok(model.scores.every((s) => s.status === "no_complete_answer"));
      }
      if (model.scores.every((s) => ["complete", "not_applicable", "indeterminate"].includes(s.status))) assessments++;
    }
    assert.ok(readFileSync(new URL(`bmj-week-results/${entry.id}.md`, root), "utf8").includes("Full-rubric item results"));
  }
  assert.equal(batch.answers_complete, answers);
  assert.equal(batch.evaluations_complete, assessments);
});

test("batch findings and every saved answer remain readable without new inference calls", () => {
  for (const file of ["FINDINGS.md", "ALL_CASE_FINDINGS.md", "PROVIDER_STATUS.md", "ITEM_RESULTS.csv"]) {
    assert.ok(readFileSync(new URL(`bmj-week-results/${file}`, root), "utf8").length > 100);
  }
});
