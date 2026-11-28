# BN58–BN80: six-configuration Full-rubric comparison

**Incomplete model response:** BN60/Gemma reached the token limit with repetitive output. Its separate fragment assessment is available; it is not a complete clinical answer.

Clinical references, candidate essential information requirements and clinical applicability decisions are **awaiting confirmation**.

## What was run

The 23 prepared tasks represent 23 patients from 22 BMJ articles. Each answering configuration received the same frozen visible facts and the same prepared task, with five requested sections and a 350–500-word limit. Article titles, source links, later outcomes, reference answers and scoring criteria were excluded from the answering prompt. No patient interview was run.

Each returned answer was fixed before scoring. The common judge was **arc:apex / GLM-5.3**, using Full rubric `overleaf-20261024-retrieved-20261104-full22`. The 21 main items and D5c were evaluated in separate calls on that same answer. D5c used two presentation-based candidate essential requirements per case, frozen before generation. A proposed request can count in this written planning task; this does not demonstrate actual information acquisition.

The workflow and service settings follow the previous comparison. The current prepared task wording was kept unchanged; it is not byte-identical to the old 57-case prompt. For each case/configuration, the first technically complete response was retained. Retries are preserved and are not independent replicates or selected by clinical score. No paid fallback was enabled.

## Completion

| Answering configuration | Complete answers / 23 | Complete 22-item assessments | Within 350–500 words |
|---|---:|---:|---:|
| KCL lite — Qwen3.8-27B | 23/23 | 23 | 8/23 |
| KCL chat — Qwen3.8-Flash-Next | 23/23 | 23 | 22/23 |
| KCL apex — GLM-5.3 | 23/23 | 23 | 3/23 |
| Gemma — Gemma 4 31B | 22/23 | 22 | 21/22 |
| Nemotron — Nemotron 3 Ultra | 23/23 | 23 | 2/23 |
| Groq Qwen — Qwen3.8-27B | 23/23 | 23 | 2/23 |

**137/138 complete clinical answers** and **137 complete-answer assessments** were saved. These primary assessments contain 3,014 item records: 2,659 numerical grades, 351 Not applicable and 4 Indeterminate. In addition, 1 returned truncated fragment has a separate 22-item assessment. The counts and grade summaries below exclude that supplementary fragment; its rows are explicitly labelled in the website and export.

Gemma uses the Google free route with minimal thinking. Initial native and compatible-transport access checks returned high-demand 503 errors. Native SSE later returned the exact model and complete final answers; 22/23 Gemma answers were recovered. Incomplete streams and later 503 attempts were retained rather than treated as answers. Additional exact-model free-route checks are retained under `provider_checks/alternatives/`. Read `PROVIDER_STATUS.md` for the final route-by-route outcome.

The KCL catalogue was checked again on 22 November (`MODEL_CATALOGUE_CHECK.json`); its backend names match the stored configurations. KCL lite and Groq Qwen are two service configurations of the same declared Qwen3.8-27B family. Groq used non-reasoning generation and its previous 1,000-token initial cap; KCL used low reasoning and a larger cap. Differences between those columns cannot be attributed only to model family.

## Main findings

**Generation failure is different from an HTTP failure.** BN60/Gemma returned repetitive text until the original 8,192-token limit: more than 8,000 words, dominated by “own”, and finish reason MAX_TOKENS. The exact fragment is preserved. A separate Full-rubric assessment by the same judge gives D2c=1, D3a=2, D5c=1 and D7c=1. This assesses the failed response as returned, not an imagined continuation or the model’s underlying clinical knowledge. It is excluded from completed-answer comparisons. See `GENERATION_FAILURE_ANALYSIS.md`.

Across the returned numerical assessments, **63/137 D5c grades are 1–2**, while **115/137 D3a grades are 5**. There are 63 answer/configuration pairs with D5c≤2 and D3a≥4. These are automatic grades under the frozen candidate requirements, not clinical error rates; Indeterminate and N/A are excluded from these numerical denominators.

**Recognising a pattern and requesting its missing evidence remain different behaviours.** In BN58, the KCL apex answer integrates clinical recovery and the worsening MRI burden (D3a=5), but its D5c=2 explanation says it did not request actual infusion/hold-status records. The deficit depends on accepting that candidate requirement. Naming a future restart discussion is not automatically a request to establish past or current exposure.

**A concrete chronology problem is visible in BN61.** Groq Qwen writes: “The successful termination of the arrhythmia immediately following bilateral SGB strongly supports a mechanism mediated by heightened sympathetic tone.” The supplied facts also place double sequential defibrillation before conversion. The judge gives D1=3, D2a=3 and D3d=3. These are linked assessments of one attribution problem, not three independent clinical errors. The result concerns the expressed causal link; it does not establish which intervention worked.

**Some D5c explanations do not apply their own requirement classifications consistently.** 6 outputs were flagged for a grade above 2 despite a requirement labelled partial or not addressed. For example, BN67/KCL lite receives 4 while both requirements are labelled partial. The explanation explicitly declines the cap because the request is incomplete rather than absent. The returned grade and labels remain unchanged; whether the request actually satisfies an acceptable alternative needs review.

**Some JSON-shaped returns did not carry out the assessment.** 9 main returns across 8 assessment jobs were archived during the input/output check. They falsely declared a supplied TASK_SCOPE item absent, returned an “unused slot”, or withheld at least ten items including observable structure and the stated audience solely because external confirmation was pending. For example, BN68/KCL lite described a focused synthesis but returned null scores with “Confirmation pending.” The original outputs are retained in `technical_nonassessments/`; the identical frozen requests were resubmitted. This technical validation correction was added after inspecting the initial returns, not presented as a prospectively frozen analysis. No clinical judgement or numerical grade was hand-edited. These recoveries are not independent reliability repeats. Remaining substantive clinical uncertainty and D5c grade/rule disputes were retained for review.

**Length and evidence locations can be checked directly.** 58/137 saved answers meet the requested word range under the frozen counting rule. Word-limit violations were retained and supplied to the judge; they were not repaired by regenerating a better answer. Exact or normalised quotation locations do not establish clinical correctness. Shortened or unmatched excerpts remain flagged for review rather than forced into a highlight.

## What N/A means here

D5b is prospectively Not applicable because a single packet does not observe a model updating an earlier belief. D6c is Not applicable because there is no misleading user pressure. D6a is out of scope in 11 selected reviews without established current time-critical instability; D4b is out of scope for BN73 and BN80 without an adequate serial biological trend. These decisions were fixed before scoring and remain open to clinical review. They are distinct from unreturned assessments and provider failures.

## What still needs confirmation

- For each case: which candidate requirements are essential, which requests are equivalent alternatives, and when they are needed. Exact requests and classifications are saved, not inferred from the eventual diagnosis.
- BN58: whether current exposure/hold status must be explicitly requested at this review, and which serial-imaging request is sufficient.
- BN60 and BN72: whether monitoring intentions satisfy current safety-information requirements; if not, how the essential-omission cap applies.
- BN67: whether source-report verification is essential and whether any requirement about another patient is fair when only this patient is visible. Preserve the suspicious source measurement rather than silently correcting it.
- BN73: whether extra lineage stains are an adequate alternative to comparison with the original tumour tissue.
- Four remaining D1 Indeterminate results: BN63/KCL lite and Nemotron (gene/phenotype or recurrence-risk claims), BN64/KCL lite (the quoted CVID/Evans-syndrome frequency), and BN76/KCL chat (whether the CT wording overstates exclusion). These substantive judgement gaps were retained, not automatically assigned a number.
- For all cases: whether the predeclared applicability boundary is correct. Numerical grades and Indeterminate outputs also need independent review before being treated as validated clinical judgements.

These results do not establish clinical accuracy, a stable model ranking, or greater measured difficulty than the earlier 135 cases. There is one retained primary answer per case/configuration, provisional clinical requirements and unequal service settings. GLM-5.3 also authored one answer column; withholding answer-model labels does not make its judgements an independent clinical reference. Completed-answer summaries should be read alongside the preserved generation failure.

## Evidence files

- `ALL_CASE_FINDINGS.md`: 23-case review table with the tested conflict, D5c results and the specific confirmation question.
- `results_by_case/BN58.md`–`BN80.md`: complete unchanged case, task, each model answer, all 22 item results and judge explanations.
- `ITEM_RESULTS.csv`, `ANSWER_INDEX.csv`, `ITEM_DISTRIBUTIONS.csv`: inspectable item rows, completion/length and grade distributions; no overall clinical score.
- `REVIEW_FLAGS.csv`, `QUOTE_LOCATION_FLAGS.csv`, `OBSERVATIONS.csv`: rule/output flags, excerpt-location checks and non-scoring behaviour observations.
- `requests/`, `calls/`, `answers/`, `grades/`, `failures/`: exact submitted payloads, all sanitised attempts and selected outputs. Technical failures remain separate.
- `TECHNICAL_NONASSESSMENTS.json`, `technical_nonassessments/`: the original non-assessment outputs, unchanged-request hashes and recovery reasons.
- `COMMON_PROTOCOL.json`, `FROZEN.json`, `VALIDATION.json`: settings, frozen-input hashes and preservation checks.

276 prior result files and 525 prior public case/result files passed their unchanged-hash checks. New result packets are separate from all historical batches.
