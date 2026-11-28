# Local clinician review: delivery and validation

Local entry: http://127.0.0.1:8088/autorubric/

This is a local installation of Label Studio Community 1.23.2. It uses no paid service and makes no model-generation calls. It is separate from the existing AutoRubric application.

## Included data

| Review batch | Contents |
| --- | --- |
| Five fixed answers | B04, B02, B03, N05 and JA09; one specified saved answer per case |
| Complete library | All 158 website case/task records, containing 922 complete saved answers |
| Incomplete output | One retained and explicitly labelled truncated answer, in a separate batch |

The inventory retains 25 source answer slots with no saved answer. Each of the 158 case/task records has at least one complete answer. The five-case batch deliberately overlaps the complete library; the batches are not additional independent patients.

Original tasks, supplied information, fixed responses and recorded interviews are retained. N05 in the five-case batch includes all five actual requests, returned information, public interim assessments and its closing note. Formatting changes apply only to the reading copy. Original strings and mappings from displayed evidence selections to their original positions are retained privately.

Model identities, old numerical grades, automated judge reasons, hidden reference answers and diagnostic source titles are absent from the clinician task payload. All formal ratings start blank.

## Rubric checked

The current compiled PDF was downloaded from the authenticated Overleaf project on 27 November 2026. Its complete extracted text matches the previously saved study PDF. The frozen 22-item rubric JSON is also identical across the checked study batches. Binary PDF hashes differ after recompilation; this was not treated as a content change.

The interface retains the 22 item definitions and score anchors, including the revised D3a and D5c. D4a–D4d, D7b and D7c offer the supplied 1/3/5 categories; the other items retain their supplied 1–5 categories. N/A and Indeterminate are separate non-numerical choices and require a reason. Clinical references and case-specific essential requirements remain **awaiting confirmation**.

Evidence: `RUBRIC_SOURCE_CHECK.json`, `DATASET_CHECK.json`, and the checked PDF and rubric in `config/`.

## Verification completed

- **65 API checks passed** in an isolated copy of the database. They cover native account login, all 22 legal score fields and reasons, partial drafts, completed-review validation, evidence quotes, reviewer isolation, frozen inputs, CSV/JSON content and original-text mappings.
- **14 delivery checks passed**, including real HTTP login and exports, preserved browser-edited reason and evidence, source-file hashes and service restart preservation.
- Browser checks opened the native scoring form, displayed all 22 rubric cards, expanded the D1 definition and anchors, and expanded N05's actual five-request record.
- In the isolated technical test copy, a reason was edited with the native Save and Update controls; a second D1 evidence passage was selected by dragging over the answer. Both were present after reopening and in the subsequent HTTP CSV export. The new quotation also mapped back to the unchanged original answer.
- The complete-library browser was filtered to BN58 and displayed its six separate fixed answers.
- Restart retained 928 task records across the three batches, both local accounts and their password hashes. The formal database still contained **0 annotations and 0 drafts** at the delivery check.
- All fingerprinted original case, score and source files remained unchanged. A pre-delivery SQLite backup was retained locally.

The in-app browser's download-automation callback did not return normally. CSV and JSON were therefore verified using authenticated native HTTP requests and inspection of the actual exported files. Browser-click download completion is not claimed as a passed check.

Evidence: `API_VALIDATION.json`, `DELIVERY_CHECK.json`, `RESTART_BEFORE.json`, and `screenshots/`. Synthetic exports and test revisions remain in the private `.runtime/` area, separate from clinician data. The isolated QA server was stopped after validation; the formal local server remains running.

## Review and export rules

Each item has a grade/status, reason and optional rule-clarification flag. Evidence highlights are item-labelled and distinguish answer passages from interview passages. An omission can be explained without a highlight. Prior exposure to scores/model identity and external or AI assistance are recorded separately.

Drafts can be saved before all items are complete. Final submission requires all 22 judgements and reasons. A highlighted passage is evidence, not a submitted clinical rating. Submitting a review does not convert the clinical reference into a confirmed gold standard.

CSV and JSON exports include only the signed-in clinician's reviews. CSV keeps unreviewed positions empty and exports N/A and Indeterminate as statuses rather than zero scores. Private researcher records retain the model/source mapping and exact original-output locations.

## Scope still pending

Clinical confirmation of reference judgements, applicability and essential requirements is still **awaiting confirmation**. Actual clinician accounts, assignment procedures and a ten-clinician operational pilot remain to be arranged. This loopback-only installation does not provide remote access or service while the Mac is asleep or off. Long-term hosting is a separate deployment step.

Use `../Start_Local_Review.command` to start the service again. See `../README.md` for account-file location, start/stop commands, storage, backups and the review workflow. Credentials and researcher mappings are kept out of version control.
