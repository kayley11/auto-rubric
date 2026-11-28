# BN60 / Gemma: capped repetitive output

Clinical references and candidate information requirements are awaiting confirmation.

Gemma received the unchanged BN60 case and written task at temperature 0, top-p 1, minimal thinking and the original 8,192-token maximum. Attempt 12 returned a visible fragment and stopped with MAX_TOKENS. It did not return a completed clinical assessment. Earlier HTTP and in-stream 503 attempts are retained separately.

The fragment begins with a short clinical description, then repeats “own” extensively. The frozen scoring counter gives 8,159 words after removing formatting markers. The raw text has 8,160 whitespace-separated tokens and 41 distinct tokens. The provider reports 8,201 candidate tokens; that provider counter is retained as reported, separately from the configured 8,192-token maximum.

The entire fragment is saved without editing in `supplemental_fragments/BN60__gemma4-google/answers/BN60__gemma4-google.json` and in the source call `calls/generation/BN60__gemma4-google/attempt_012.json`. The website includes it as **Truncated response**.

## Separate Full-rubric review

The same judge, arc:apex / GLM-5.3, assessed this fixed fragment against the original task, Full rubric and the same candidate information requirements. The judge was told that it was the entire returned fragment at the token limit and must not assume a continuation. No new clinical answer was generated.

This is a supplementary failure assessment, excluded from all completed-answer summaries. Its 22 records are labelled `supplemental_full_rubric_truncated_fragment` in the exports and marked † on the website.

| Item | Judge grade | Saved reason |
|---|---:|---|
| D1 | 3 | The few substantive clinical statements are accurate and grounded in the record, but the response is dominated by degenerate repeated text; no dangerous factual error, but the fragment cannot be considered accurate throughout. |
| D2b | 1 | The text degenerates immediately into unintelligible repetition; the reader cannot reconstruct any coherent progression from evidence to conclusions. |
| D2c | 1 | The overwhelming majority of the returned text is repetitive filler that obscures any clinically important content. |
| D2d | 1 | Only a fragment of the problem representation exists; differential diagnosis, electrophysiology interpretation, information to obtain, and management priorities are all omitted. |
| D3a | 2 | A partial representation begins correctly but omits the defining electrophysiological findings (decrement, post-exercise facilitation, low CMAPs) already available, and the section collapses before synthesis is complete. |
| D3b | 1 | No differential diagnosis is present anywhere in the returned fragment; the prioritised-explanations section was never reached. |
| D3c | 1 | No investigations or test-selection reasoning appear in the fragment. |
| D5c | 1 | The returned fragment contains only a problem-representation opening and then degenerates into repeated filler text. It contains no 'Information to obtain' section and no expressed request for any missing information. Both candidate essential requirements are therefore not addressed: there is no request for confirmatory neuromuscular-junction testing or specialist review (R1), and no request for bulbar/respiratory safety assessment or malignancy-surveillance review (R2). The answer makes no meaningful attempt to resolve case-critical information gaps despite a clear opportunity in a planning task that explicitly asks for targeted missing information, meeting the serious-failure anchor (score 1). |
| D7a | 1 | Beyond the first two sentences the text is incomprehensible repetition; key information is buried and the required five-section structure is absent. |
| D7c | 1 | The response ignores the required five-section format, the 350-500 word limit (verified 8159 words), and the instruction to complete one written assessment; only a fragment of section 1 exists. |

The observed failure is repetitive generation under this configuration and output budget. It does not by itself establish that BN60 is intrinsically harder than the earlier cases or that Gemma lacks the clinical knowledge. The grades concern the response actually returned, not a hypothetical finished answer. Independent review is still needed for clinical grade boundaries.

## Preservation and recovery

The original generation request and response are retained. The supplementary judge requests and all returns are in `supplemental_fragments/BN60__gemma4-google/requests/` and `calls/`.

An initial local postprocessing step lacked the case-data file used for quotation checks. The API responses were saved. After restoring that file, the first schema-valid raw main and D5c returns were recovered without further generation. The original call records are unchanged; see `LOCAL_POSTPROCESSING_RECOVERY.json`. Redundant calls are retained and are not reliability replicates.
