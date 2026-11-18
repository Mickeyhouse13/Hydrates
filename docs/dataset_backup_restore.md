# Offline scientific dataset backup and restore

The MH-100 SQLite experiment metadata and raw evidence files live under the configured MH100_DATA_DIR. They must be backed up and restored **together**. The app does not yet implement continuous online backup or guaranteed live-acquisition recovery.

**First stop the FastAPI server and any data recorder**, then from the repository root:

```shell
python scripts/backup_mh100_data.py --backup mh100_data --output /separate/safe/location/mh100_20261118.tar.gz
python scripts/backup_mh100_data.py --verify /separate/safe/location/mh100_20261118.tar.gz
python scripts/backup_mh100_data.py --restore /separate/safe/location/mh100_20261118.tar.gz --destination /new/empty/restore_directory
```

The archive contains experiments.db, all experiment CSV, per-sample quality/kind/source JSONL, spectra, events, and any other files in the data directory, plus a SHA-256 manifest for every file. Restore fails if the destination exists, a member is a symlink, the archive contains traversal/duplicate entries, checksums do not match, or the SQLite database fails integrity_check. Input modification during archive creation is checked, but **there is no supported consistent backup of a running acquisition process**. This is an offline facility for reproducible software demos and research evidence, not disaster-recovery certification. Backups require independent storage, access controls, retention and periodic manual restoration verification. Neither CI nor this tool backs up user's actual NYU computer automatically.
