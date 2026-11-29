# Label Studio PostgreSQL migration rehearsal

Recorded locally on **28 November 2026**; prepared for GitHub on **29 November 2026**. The active clinician service retains its original SQLite database. This update provides the rehearsal code and redacted technical records.

## Code

- [`prepare_migration_backup.py`](../label-studio/scripts/prepare_migration_backup.py) opens the source database read-only, creates a consistent SQLite backup, copies the private runtime/configuration and source mappings, and checks table hashes, foreign keys, integrity and file hashes.
- [`rehearse_postgres_migration.py`](../label-studio/scripts/rehearse_postgres_migration.py) creates an isolated loopback-only PostgreSQL 16 Docker instance, applies the pinned Label Studio schema, copies the verified snapshot, preserves IDs and sequences, and checks all migrated business values. It then runs synthetic reviewer tests, restarts PostgreSQL, creates a private `pg_dump` and restores it into a separate database for comparison.

Both published scripts are byte-identical to the locally validated scripts. [Publication provenance](../label-studio/validation/postgres-rehearsal-20261128/PUBLICATION_PROVENANCE.json) records their hashes and the original/shared validation-record hashes.

## Recorded verification

| Check | Result | Evidence |
| --- | --- | --- |
| Consistent private snapshot | Passed; 158 cases/tasks, 923 active complete answers and existing accounts retained | [Backup checks](../label-studio/validation/postgres-rehearsal-20261128/BACKUP_VERIFICATION.json) |
| SQLite to PostgreSQL copy | All 82 non-SQLite-system tables matched in row count and business-field values, including IDs, relationships and password hashes | [Copy checks](../label-studio/validation/postgres-rehearsal-20261128/POSTGRES_COPY_VERIFICATION.json) |
| Ten concurrent synthetic reviewers | Ten independent request streams completed three draft saves each, submissions, idempotent retries, restoration, own exports and exact evidence projection | [API concurrency](../label-studio/validation/postgres-rehearsal-20261128/TEN_REVIEWER_POSTGRES_API.json) |
| Same reviewer in two concurrent tabs | One save accepted and the stale write rejected with HTTP 409 | [API concurrency](../label-studio/validation/postgres-rehearsal-20261128/TEN_REVIEWER_POSTGRES_API.json) |
| PostgreSQL restart | All ten synthetic submitted reviews remained | [Restart checks](../label-studio/validation/postgres-rehearsal-20261128/POSTGRES_RESTART_AND_DUMP.json) |
| Private dump restored into another database | All 82 tables matched | [Restore checks](../label-studio/validation/postgres-rehearsal-20261128/POSTGRES_BACKUP_RESTORE.json) |
| Original workspace preservation | All original database table values and 983 accompanying source files unchanged | [Preservation](../label-studio/validation/postgres-rehearsal-20261128/LIVE_PRESERVATION.json) |
| Original local service | Existing health endpoint returned HTTP 200 | [Local health](../label-studio/validation/postgres-rehearsal-20261128/LIVE_HTTP_HEALTH.json) |

The two storage-specific adaptations are explicit: legacy SQLite text in JSON fields is converted using Django's decoded-value semantics, and PostgreSQL rebuilds the generated `project.search_vector` search field. Original case, task, answer and interview contents remain preserved. SQLite's internal sequence information is used to set PostgreSQL sequence values.

## Reproduce on a private local workspace

Prerequisites: the configured Label Studio workspace from this repository, its generated blinded data and private mappings, the pinned Python environment, a running local Docker engine and the official `postgres:16-alpine` image. The recorded image digest was `sha256:f2f98726820d0342055351c6e9d36e705f5bfffb3dd53ff556325114b08afb6d`.

Run from `label-studio/`:

```sh
.venv/bin/python scripts/prepare_migration_backup.py
.venv/bin/python scripts/rehearse_postgres_migration.py \
  --snapshot '.runtime/migration_snapshot_REPLACE_WITH_REPORTED_UTC_STAMP'
```

Replace the quoted snapshot directory with the verified path printed by the first command. An ordinary run creates a new private PostgreSQL rehearsal. `--private` can resume an interrupted matching rehearsal; `--persistence-only` requires its completed copy and concurrency records. These are rehearsal controls, not a production cutover command.

The snapshot includes private credentials and identity mappings, which stay under ignored `.runtime/`. The generated PostgreSQL credentials, logs, data volume and dump also remain private. The script stops its rehearsal container after its validation block; it retains the volume and dump. Review private startup state separately if startup was interrupted before that block.

The scripts create local records under ignored `validation/POSTGRES_MIGRATION_PREP_20261128/`. Only the reviewed copies in `validation/postgres-rehearsal-20261128/` are shared. The shared copies omit private local paths, the private snapshot fingerprint, process IDs and installation identifiers. Original local records remain available privately.

## Remaining deployment steps

1. Obtain an approved always-on host and persistent storage.
2. Configure the production hostname, HTTPS, access policy, individual clinician accounts, supervision and protected backups.
3. Verify multiple real browser sessions and remote access while the original Mac is off.
4. Perform the final consistent migration and single-writer cutover, retaining the old environment for recovery.

The recorded concurrent test uses Django API clients and synthetic entries in the isolated PostgreSQL database. It supplies no clinical reference ratings and does not establish production capacity or remote availability. No paid cloud service was created. Clinical references and essential requirements remain **awaiting confirmation**; N/A and Indeterminate remain non-numerical.

See the [five-step status](../label-studio/validation/postgres-rehearsal-20261128/MIGRATION_STATUS.json). Historical cases, model answers, numerical grades and complete research outputs remain retained in the repository and original private workspace. This sync contains no API keys, passwords, account/review database, private identity mapping, clinician export or private backup.

The [29 November preservation check](../label-studio/validation/postgres-rehearsal-20261128/SYNC_PRESERVATION.json) reconfirmed all 83 SQLite tables, including its internal sequence table, and 983 accompanying files against the retained snapshot. [Publication checks](../label-studio/validation/postgres-rehearsal-20261128/PUBLICATION_CHECKS.json) cover the staged file scope, script hashes, document links, recorded results, secret screening and ignored private paths.
