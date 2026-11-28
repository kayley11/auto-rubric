# Label Studio clinician review update

The clinician page now saves reason text directly into native Label Studio drafts while it is typed. It restores grades, reasons and the current item, and provides a focused reading/scoring layout with all 22 item links and completion progress. Clinicians can submit a complete review and continue to the next answer they have not reviewed in the same batch.

## Included

- Same Label Studio accounts, frozen tasks, saved answers, Full rubric and CSV/JSON export format.
- Case/task, answer and recorded-interview tabs, with the original native workspace available from the help section.
- Explicit unsaved, saving, saved, connection-error and conflicting-edit states; retry and recovery of text kept in the current browser tab.
- Homepage draft-resume link, draft badges, required-field navigation and prior-exposure/assistance declarations.
- Explicit confirmation before a selected answer/interview passage becomes linked evidence.
- Append-only submitted revisions linked to earlier native annotations; old submitted grades and reasons remain preserved.

Clinical references and essential requirements remain **awaiting confirmation**. N/A and Indeterminate remain non-numerical.

## Verification

Implementation checks on 28 November 2026 passed:

| Check set | Passed | Evidence |
| --- | ---: | --- |
| Focused review APIs, draft restoration, permissions, CSRF, quote offsets, conflicts, idempotency and retained revisions | 52 | [API checks](../label-studio/validation/clinician-ux-20261128/API_CHECKS.json) |
| Existing native review APIs and export | 65 | [Native API regression](../label-studio/validation/clinician-ux-20261128/NATIVE_API_REGRESSION.json) |
| Case grouping, native filters, export and frozen input preservation | 96 | [Batch regression](../label-studio/validation/clinician-ux-20261128/BATCH_REGRESSION.json) |
| Browser workflow and persisted/exported results | Recorded walkthrough | [Browser and export checks](../label-studio/validation/clinician-ux-20261128/BROWSER_AND_EXPORT_CHECKS.json) |

Browser checks covered typing a reason without Enter or Tab, refreshing, restoring the current item, pausing/restarting the isolated server, retrying a failed save, explicit evidence linking, completing 22 items and submitting to the next blank answer. N05's five actual saved requests remained visible. The existing local login also opened the updated B03 page successfully.

The test reviews used separate databases and synthetic technical text. The recorded local deployment checks found unchanged task/answer data, old scores, account credentials, frozen rubric and original case/result files. The study inventory remains 158 case/task records, 923 complete saved answers and sixteen case batches. See the [preservation record](../label-studio/validation/clinician-ux-20261128/DEPLOYMENT_PRESERVATION.json).

## Screenshots

These screenshots show the isolated technical review environment; their entries are excluded from clinical analysis.

![Restored reason and grade](../label-studio/validation/clinician-ux-20261128/screenshots/03-draft-restored.jpg)

![Item navigation and restored position](../label-studio/validation/clinician-ux-20261128/screenshots/04-navigation-and-position-restored.jpg)

![Connection error with retained text](../label-studio/validation/clinician-ux-20261128/screenshots/05-unsaved-connection-warning.jpg)

![Explicitly linked evidence](../label-studio/validation/clinician-ux-20261128/screenshots/06-evidence-linked.jpg)

![All 22 items completed](../label-studio/validation/clinician-ux-20261128/screenshots/07-all-items-complete.jpg)

![Next unreviewed answer opened blank](../label-studio/validation/clinician-ux-20261128/screenshots/08-next-answer-opened.jpg)

![Original interview records retained](../label-studio/validation/clinician-ux-20261128/screenshots/09-interview-preserved.jpg)

## Shared package

This update contains application code, documentation and technical validation records. API keys, passwords, local account/review databases, generated blinded imports, private identity mappings and clinician exports remain local and excluded by the repository rules. Installation-specific URLs and private database paths are omitted from shared verification copies; the original local records remain preserved.
