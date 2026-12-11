# Operations, upgrades and recovery

## Health and diagnostics

```bash
curl -fsS http://127.0.0.1:8080/api/health
docker compose ps
docker compose logs --tail=200 -f origamitasks
```

Observe job history and audit records in the UI. Keep the API on one instance: current SQLite queue and in-process scheduler do **not** support horizontal multi-instance scheduling.

## Update from Git (UI)

The **Updates** page sends `check` or `apply` requests to the database; it does not run Git inside the API container. A separately installed `ops/update-worker.py` on the host performs tightly scoped Git operations. Install with `sudo bash ops/install-updater.sh` from `/opt/OrigamiTasks`, select Production (main) or Development (dev) in the UI, then test in staging.

**Safe release checklist:** protected Git branch, reviewed commit, CI green, backup of database and `.env`/Vault key, check update, apply to pre-production, test, then production. Avoid automatic updates of arbitrary untrusted refs or workflows without approval.

## Backup

Stop the app cleanly or take SQLite's **consistent backup** API; do not only copy the main `.db` file while WAL is active. Back up `data/` including transfer assets/known_hosts as needed, `.env`, SSL configuration and an **independent protected copy** of `VAULT_KEY`. Never store backup secrets alongside publicly accessible archives.

Example when the service is stopped:

```bash
docker compose down
sudo tar -czf /root/origamitasks-backup-$(date +%F).tar.gz data .env
sudo chmod 600 /root/origamitasks-backup-*.tar.gz
docker compose up -d
```

## Restore and rollback

1. Stop services, capture diagnostics, preserve current failed state.
2. Check restore media integrity and retrieve the **matching** Vault key.
3. Restore data and environment with correct ownership; checkout the last tested Git release.
4. Rebuild/restart containers, verify health, log in and test a non-destructive workflow.
5. Review interrupted or queued runs manually before resumption; side effects may already have happened.

## Monitoring

Monitor API health, container restarts, filesystem space, failed jobs, oldest queued run, LDAP connectivity, token expiration and integration availability. Export to Zabbix/Prometheus is a roadmap item; until then poll health and use central syslog for host logs.


### GitHub releases and in-browser update dry run

GitHub Actions .github/workflows/release.yml automatically publishes a **prerelease** from a vX.Y.Z-rcN tag, or a **stable release** from a vX.Y.Z tag, after verifying the version and passing Python/JavaScript and strict bilingual documentation checks. Release tags are explicitly created against reviewed commits; regular pushes publish nothing.

On the Docker host, `sudo bash ops/install-updater.sh` installs `origamitasks-update.service`. Docker access is highly privileged and must be restricted to authorized administrators. The official Git origin is pinned; the channel is persisted in SQLite and GIT_BRANCH is only the initial default. The Updates page exposes the worker heartbeat. A behind or divergent channel cannot be installed.

The « Test update (dry run) » button validates the pinned Git origin, fast-forward ancestry, Docker Compose configuration and writable data directory **without merging, installing or restarting**. This does not prove that a real upgrade will succeed or that schema migrations can be rolled back. Keep backups and perform a separate real-world test.


### Encrypted browser backups
Administration → Backups allows administrators to create and download a consistent SQLite export, checked with quick_check and encrypted using Fernet and the existing VAULT_KEY. Database limit: 128 MiB. Keep an independent copy of the key and .env for recovery. Transfer files, known_hosts and host settings are not included. Archives remain in data/secure-backups. Optional daily scheduling is disabled initially, with configurable time, IANA timezone and retention of 1–365 automatic archives (30 by default). At most one missed occurrence is processed after downtime. Retention runs only after a successful automatic export and never removes manual archives. The UI shows attempt history and the next due time. Browser restore is not yet available. For recovery, stop all SQLite users, back up current state, decrypt offline using the matching key, validate the database before replacing it and start a compatible version.

### Verify an archive before recovery
Verify authenticates and decrypts the archive using the current key, checks SQLite integrity and foreign keys, and displays counts of workflows, users, connections, runs and revisions. The live database is unchanged. For offline recovery use an isolated staging instance with the matching key and no access to production targets; stop the engine and host maintenance service before replacement. Backups may contain queued tasks and active schedules. Automated restoration is not yet provided.

### Import a downloaded archive
Administration → Backups → Import accepts .fernet files authenticated with the current VAULT_KEY. The file is verified before storage under a fresh server-generated name. Import does not replace the live database and imported archives are exempt from automatic retention. File limit: 256 MiB; decrypted SQLite limit: 128 MiB. Adjust the reverse proxy request size limit if needed.

### Offline restoration from the console
After updating, restart the host maintenance unit (`systemctl restart origamitasks-update.service`) once to load the new worker. The Restore action verifies local or imported archives and requires typing RESTAURER. Stop active workflows and agent operations first. The worker stops the container, creates an encrypted safety backup, prepares and migrates a staged database, invalidates sessions, interrupts queued work, disables workflows, Zabbix rules and backup scheduling, then replaces SQLite and restarts the container. A failed restart triggers a rollback attempt. Keep the original vault key and an independent backup; test in staging before production. External effects already performed cannot be rolled back.

### Restore maintenance barrier
While a restore request or rollback database exists, API operations (except health) and new queue claims are suspended. A maintenance worker interrupted during restore attempts to recover the previous database instead of replaying the restore. A remaining rollback database keeps the barrier active for host inspection. Restart the host worker after installing this release. The import endpoint permits its documented 256 MiB encrypted file limit; proxy limits still apply.

### External NFS backup copy
Mount a dedicated NFS export on the host at `/mnt/origamitasks-backups` and grant the maintenance service account write access. Configure persistent mounting separately on the host; the application never mounts shares or accepts arbitrary host paths. Restart the maintenance service after updating. Enable external copies in Administration → Backups. New manual and scheduled exports are queued, and existing archives can be queued with Copy NFS. The worker checks the exact NFS mount, copies encrypted files without overwriting and verifies SHA-256. Failed or pending copies are protected from local automatic retention; retry manually after fixing storage. Remote retention is independent and must be configured on the storage system. SFTP is not yet available. Test the actual mount before relying on this copy.

### External SFTP copy
In Administration → Backups, enable SFTP, select a dedicated SSH vault connection with a host and authentication, and enter an existing absolute remote directory. Approve the SSH host key independently through the existing host-key approval interface first. SFTP always uses strict host-key checking, even if other SSH tasks use TOFU. Manual and scheduled archives are queued independently of NFS. Transfers use a temporary file, read-back SHA-256 verification, and standard non-overwriting SFTP rename. Failed copies are protected from local retention and can be retried manually. Remote retention and permissions must be managed on the destination. Changing the SFTP destination invalidates previous copy statuses. Test using a restricted backup account before relying on remote storage.

### Backup notifications and local archive management
Configure optional Matrix backup alerts with an existing Matrix vault connection and room. Failures are reported and successes are optional; previous results are not replayed on activation. Delivery is best effort, with no automatic retry after failure. The archive page shows filesystem capacity, free space and archive size. A warning appears below 10% or 512 MiB free, and backup creation checks temporary space. Administrators may delete local archives except the last one and those with pending or active transfers. Remote copies are not deleted. Configurable quotas are not included yet.
