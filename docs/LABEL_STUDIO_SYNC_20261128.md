# Label Studio and BN60 recovery sync

The repository now includes the local clinician-review platform in [`label-studio/`](../label-studio/README.md), the stable ten-case grouping and the complete BN60 Gemma recovery record.

## Included

- Full 22-item independent ratings, definitions/anchors, reasons, answer/dialogue evidence highlights, drafts and reviewer-specific CSV/JSON exports.
- One All cases project: 158 case/task records, 923 complete answers, fifteen ten-case batches and a final eight-case batch.
- A fresh-checkout preparation workflow that rebuilds the blinded library from repository source packets and creates new private local accounts. It imports no accounts or passwords from the original Mac.
- BN58–BN80 source packets and website routing, required to reconstruct the complete 158-case library. The earlier 135 case entries and existing score packets are preserved.
- BN60's unchanged generation request, complete 465-word Gemma response, fresh 22-item common-judge assessment, all provider attempts, and the original truncated fragment and its separate grades. The duplicated opening passage and D1 quote-source flag are retained.
- Checked Full rubric PDF/JSON and recorded installation, browser, grouping and recovery verification.

Clinical references and essential requirements remain **awaiting confirmation**. Human ratings are blank on a fresh installation. Repository research outputs and blinded clinician task payloads are separate.

## Excluded

API keys, login passwords, `.env` files, session secrets, local account/review databases, generated blind imports, private model-to-review mappings and local clinician exports are excluded from the commit. The original Mac's private database and accounts remain in place. A GitHub sync does not back up private clinician ratings.

## Verification for this checkout

- Fresh preparation rebuilt all 158 cases and 923 complete answers from repository files.
- 65 native review API checks passed in a separate synthetic database.
- 96 current grouping/filter/export checks passed. The original installation's 99-check record also remains as dated evidence; the fresh installation has no archived optional projects.
- Repeated setup preserved task IDs/text, accounts/passwords and clinical-review counts.
- Eight case/result integrity tests and four hosting-worker tests passed; the frontend build passed.
- Frozen source files, full provider answer text, the prior BN60 fragment and the other five model outputs are checked by hashes/content comparisons.
- A staged-package scan checks known credential values, forbidden private/runtime paths, SQLite files and private keys before push.

The recorded 37-check recovery audit is retained in [`arena/study-data/bn60-gemma-retry-20261128/`](../arena/study-data/bn60-gemma-retry-20261128/README.md). Original provider requests/returns and frozen inputs retain their exact bytes. Local review identifiers and machine-specific paths in ancillary reports are redacted.

This sync updates GitHub source and evidence. It does not deploy a public Label Studio service or change the running Mac workspace.
