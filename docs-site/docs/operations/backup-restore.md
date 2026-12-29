---
sidebar_position: 1
---

# Backup and restore

```bash
./opensoundroom.sh backup                          # the app is running
./opensoundroom.sh restore backups/<date_time>     # asks first; --yes does not
```

A backup is a folder `backups/<date_time>/`, readable only by you:

| File | What it holds |
| --- | --- |
| `db.dump` | the database (jobs, outputs, licence acceptances, settings), in `pg_dump`'s custom format |
| `outputs.tar` | the generated and imported files, from the volume or from `OPENSOUNDROOM_OUTPUT_DIR` |

**Not in it:** `.env`, the secrets (each install makes its own with `./setup-opensoundroom.sh`) and the
model store, which can be downloaded again. A dump holds your prompts and lyrics: protect it like them.
A backup on the same disk does not survive the loss of that disk, so copy `backups/` somewhere else.
`backups` may be a link to a folder elsewhere.

## Restore

A restore stops the app, loads the dump into a second database, puts the files back and only then
replaces the database with the loaded one. A dump that does not load leaves your database as it was, and
the app is started again. A restore that was interrupted can be run again.
Files that are already there and not in the backup are kept.

Into an empty install, run the setup first:

```bash
./setup-opensoundroom.sh
./opensoundroom.sh restore /path/to/backup
```

A relative path is taken from the folder of `opensoundroom.sh`. Restore a backup into the same version
of OpenSoundRoom or a newer one: the migrations run on the next start.
