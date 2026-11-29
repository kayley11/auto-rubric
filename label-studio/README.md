# AutoRubric clinician review with Label Studio

A free, local Label Studio Community **1.23.2** workspace for independent clinical review. Human review makes no model API calls.

## Cases and ten-case batches

The single active project, **All cases**, contains **158 case/task records and 923 complete saved answers**. Cases follow natural case-code order and are arranged into **16 batches**: fifteen groups of ten and a final group of eight. All answers for a case stay together. `config/case_batch_membership.json` records stable membership; native project, task and view IDs are generated separately in each installation.

The 28 November BN60 Gemma recovery is included. Its earlier truncated output and separate assessment remain in `../arena/study-data/bn60-gemma-retry-20261128/history/` and the website display history. The inventory also retains 25 source slots with no saved answer.

Only All cases is created on a fresh installation. The Mac installation's optional five-answer and fragment projects were reversibly archived; its accounts, review database and private identity mappings are not distributed.

## Scoring and blinding

All **22 Full rubric items** have definitions, evidence boundaries, permitted anchors, a blank grade/status, a required reason and a rule-clarification flag. D4a–D4d, D7b and D7c use 1/3/5 categories; other items retain their supplied 1–5 categories. N/A and Indeterminate remain non-numerical.

The frozen rubric includes revised D3a and D5c. Its text was checked against the compiled Overleaf PDF on 27 November 2026; the PDF and comparison record are included. Local setup uses that snapshot rather than claiming a new live check.

Clinician task payloads exclude model identity, old grades, judge reasons, source titles/URLs, hidden outcomes and reference answers. Each installation creates a new private blind namespace. Research source packets retain model results for reproducibility and are separate from the blinded import.

Reviewers can highlight item-labelled answer/dialogue evidence, save partial drafts, resume reviews and export their own CSV/JSON by batch or across all cases. Display spans map back to unchanged original text. Submission requires all 22 judgements and reasons. Clinical references and essential requirements remain **awaiting confirmation**.

## Local setup

Use Python 3.12 and Node.js. On macOS, double-click `Setup_Local_Review.command`, or run:

```sh
cd label-studio
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/setup_local.py
```

Setup reads repository source packets, builds blinded tasks and creates new private local researcher/clinician accounts. It opens no cloud or paid service. `requirements.lock.txt` records the original pilot's installed versions.

Default entry: **http://127.0.0.1:8088/autorubric/**. Generated credentials are in `.runtime/local_accounts.json`, with private file permissions. Credentials, databases and mappings are ignored by Git. No password or provider key is imported from the original Mac.

```sh
.venv/bin/python scripts/control.py start
.venv/bin/python scripts/control.py status
.venv/bin/python scripts/control.py restart
.venv/bin/python scripts/control.py stop
```

`AUTORUBRIC_REVIEW_PORT` selects another loopback port. `scripts/setup_local.py --prepare-only` prepares without starting a server. Repeated setup preserves task IDs, accounts and reviews. Changed answers receive new review identities, and archived mappings are retained.

## Clinician workflow

1. Choose a batch, case and saved answer.
2. Read the original task, supplied information and actual interview where present.
3. Use the 22-item navigation to enter grades/statuses and reasons. The progress indicator counts items with both a judgement and a reason.
4. Select an exact answer/interview passage, then confirm **Link selected passage** for the current item.
5. Record prior exposure and external/AI assistance; flag unclear requirements or rules.
6. Reasons and notes save automatically while typing. Check **Draft saved** before leaving; refresh restores the saved fields, current item and reading tab. The homepage also offers **Resume my draft**.
7. Submit all 22 judgements, or use **Submit & next answer** to continue to the next answer not yet reviewed by you within the same batch. Export one batch or all your reviews.

Answer links now open the focused clinician view at `/autorubric/review/<task_id>/`. It uses the same native Label Studio accounts, drafts, annotations and export format. The original native workspace remains available from its help section. No database migration or account reset is needed.

The save status distinguishes unsaved text, saving, saved drafts and connection failures. If saving fails, text stays in the current tab, with retry and a download option. Conflicting edits in another tab are rejected rather than overwriting that saved work. Submitting a revision appends a native annotation linked to the earlier review; existing submitted scores and reasons are retained. Clinical references and essential requirements remain **awaiting confirmation**.

A local integration isolates signed-in clinicians' annotations and freezes imported inputs. This pilot does not supply all Enterprise assignment/hosting features. Remote access and service while a Mac is off require separate deployment.

## Retained files and validation

Tracked files contain code, the frozen rubric, grouping and technical verification. Generated `data/`, `researcher_only/`, `.runtime/`, exports, credentials and databases are untracked. Back up `.runtime/label_studio/`, `researcher_only/` and `config/` together privately; GitHub sync is not a backup of clinician accounts or ratings.

`validation/recorded-20261128/` retains the original installation's 65 API checks, 99 grouping checks and browser/restart records, with local identifiers and paths redacted. `scripts/validate.py` exercises review rules in a separate technical database. `scripts/validate_batches.py` verifies current membership, native filters, exports and input preservation.

`scripts/validate_clinician_review.py` checks the focused view, exact reason restoration, reviewer isolation, CSRF, legal grades, quote offsets, save conflicts, idempotent submission and preservation of earlier review versions on a separate database. `validation/clinician-ux-20261128/` records its checks and the browser/export verification.

The BN60 requests, complete provider returns, fixed answer, fresh judge evaluations, original fragment and 37 recovery checks are in `../arena/study-data/bn60-gemma-retry-20261128/`.

## Local PostgreSQL migration rehearsal

The 28 November rehearsal copied a private snapshot into an isolated local PostgreSQL 16 database and verified 82 tables. Ten synthetic reviewers exercised concurrent native login, draft saves, submissions, separate exports and conflicting-tab protection. PostgreSQL restart persistence and restoration of a private database dump into another database also passed. The two scripts and reviewed technical evidence are included; private snapshots, passwords, account/review databases and dumps remain local.

The active local review service continues to use its original SQLite database. Always-on hosting, production HTTPS, real clinician accounts and remote multi-browser validation remain pending. Clinical references and essential requirements remain **awaiting confirmation**. See the [rehearsal instructions and results](../docs/LABEL_STUDIO_POSTGRES_REHEARSAL_20261129.md).
