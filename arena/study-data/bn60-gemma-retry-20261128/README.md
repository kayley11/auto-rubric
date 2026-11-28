# BN60 Gemma 4 31B recovery · 28 November 2026

This folder retains the original answering request, both provider attempts, the complete final response, fresh Full rubric judge requests/returns and the prior truncated response with its separate assessment.

The same BN60 record, task, Google Gemma model, temperature 0, top-p 1, minimal thinking and 8,192-token limit were used. The first request returned HTTP 503; the second ended with **STOP** and **465 words**, within the requested 350–500 words. The original text is retained, including its duplicated opening passage. This was the first technically complete retry, with no selection based on clinical grades.

The existing common GLM-5.3 / arc:apex judge assessed all 22 Full rubric positions: **19 numerical grades and 3 N/A decisions**. D5c used the original candidate requirements in a separate request. Clinical references and essential requirements remain **awaiting confirmation**. One D1 quotation matches the case input rather than the candidate answer; its original grade and source flag are retained.

## Evidence

- `requests/generation/`, `calls/generation/`, `answers/`: unchanged request, two provider attempts and exact final answer.
- `requests/grading/`, `calls/grading/`, `grades/`: fresh evaluation requests, complete returns and item records.
- `SOURCE_RUBRIC.json`, `FROZEN.json`, `CASES_RESEARCHER_ONLY.json`, `packets/`: frozen evaluation inputs and checksums. Researcher-only describes their scoring role; these reference fields are excluded from clinician task payloads.
- `BN60_CURRENT_PACKET.json`: current saved answer and grades. The other five models' records are unchanged.
- `history/original-fragment/`: original incomplete answer, original separate grades and transport attempts.
- `VALIDATION.json`: recorded 37-check local recovery audit; private review IDs are removed from the shared copy.
- `original_scripts/`: original workspace scripts retained as audit source. Their historical workspace paths/dependencies are not the fresh-checkout setup entry point.

The current website display copy is `../../public/bmj-week-results/BN60.json`; its previous packet is in `../../public/bmj-week-results/history/`. Other original cases, answers and scores remain in place.

The complete answer is included in the repository's [Label Studio workspace](../../../label-studio/README.md), **Batch 09 → BN60**. Native task IDs and blind identities are generated locally and are not shared from the original Mac. Clinician ratings start empty. The library has 923 complete answers across the same 158 cases/tasks.

No provider credentials, account passwords or local account/review database are included. The source and result artifacts preserve complete model text. Machine-specific paths and private local review IDs in ancillary verification metadata are redacted; provider requests/responses and frozen source inputs retain their exact bytes.

Google's [pricing page](https://ai.google.dev/gemini-api/docs/pricing/) lists Gemma 4 input/output as free; its [503 guidance](https://discuss.ai.google.dev/t/handling-429-503-errors-from-the-gemini-api/124640) recommends backoff/retry for temporary service overload. No paid fallback or additional billing service was enabled.
