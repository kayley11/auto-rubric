# All cases: ten-case review batches

Updated on 28 November 2026.

The active workspace and native Label Studio project list now show only **AutoRubric · All cases**. The former five-fixed-answer and incomplete-output projects are soft-archived. Their tasks, original texts and any reviews are retained in the database; a pre-change SQLite backup and project manifest are also saved privately.

All 158 case/task records and 923 complete saved answers remain in the active project. Cases are ordered naturally by case code and divided into 16 stable batches: fifteen batches of ten cases and one batch of eight. The exact membership and corresponding native saved-view IDs are recorded in `config/case_batches.json`. Every answer for a case remains in the same batch and keeps its existing task ID.

Each batch can be opened in the case browser or as a native Label Studio saved view. CSV and JSON exports can cover one batch or all cases. CSV includes `batch_id`. Unreviewed grades stay empty, and clinical references and essential requirements remain **awaiting confirmation**.

## Meaning of the archived incomplete output

The saved record is a **BN60 Gemma 4 31B answer-generation output marked `truncated`**. Its saved reading text is 32,828 characters and ends in repeated words. This status describes an incomplete model response; it does not mean a clinician has yet to finish rating an otherwise complete response. The fragment remains in the archive. A complete Gemma retry was added on 28 November 2026. BN60 now has six complete saved responses in All cases; the earlier fragment and its grades remain archived.

Evidence: unchanged source packet `auto rubric/arena/public/bmj-week-results/BN60.json`; private record `[LOCAL_REVIEW_ID]`; archived project 3 and `data/incomplete_outputs.json`.

## Verification

**99 checks passed** in `TEN_CASE_GROUPS_CHECK.json`: one visible project, sixteen batch sizes, every case in exactly one batch, all 923 complete answers covered, native filtered API results, per-batch CSV content, JSON exports, invalid/archived route handling, unchanged task IDs/text, unchanged human reviews/drafts and unchanged source-file hashes.

Browser checks confirmed Batch 01 contains B01–B10 and opens its native saved view with **60 / 923** answer tasks, with Batch 01 selected. The current homepage shows the sixteen batch cards. No clinical ratings were entered for this change.

The initial setup's five-case validation remains historical evidence. Current clinician navigation and exports use only the active All cases project.
