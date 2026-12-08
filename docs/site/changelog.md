# Changelog

## 0.3.48-rc1 — Matrix configured entirely in the Vault

- Admin-created Matrix vault profiles now authorize their own HTTPS homeserver for diagnostics and workflow messages.
- Removed `MATRIX_ALLOWED_HOSTS` from `.env` requirements; adding a connection needs no server restart.
- Strict HTTPS validation, bound bot tokens to the saved origin, restricted ports and refusal of local/special addresses.
- Existing whoami, room membership and explicit send tests preserved; security and regression coverage added.


## 0.3.47-rc1 — Workflow completion dependencies

- A workflow can run after another workflow succeeds or fails, configured in the scheduler UI.
- Atomic source completion / child enqueue with a unique SQLite idempotency index.
- Parent run metadata only, cycles rejected, chain depth bounded to 32.
- Admin-only configuration; deleting referenced source jobs is blocked.
- Supports one source and one result per child; multi-source joins and parallel DAG remain future work.


## 0.3.46-rc1 — Accurate catalog and JSON/CSV tasks

- The task catalog clearly separates working capabilities from planned features across eight families; Proxmox is no longer falsely presented as entirely unavailable.
- Introduced the native `data` task adapter: limited JSON key/index selection, JSON formatting, CSV-to-JSON, and JSON-to-CSV.
- Size-limited transformations with no dynamic code evaluation or network access. Outputs chain into later workflow steps.
- UI, tests and bilingual task reference updated. DR remains out of scope.

## 0.3.45-rc1 — Orchestrator-only

- Removed the protected-VM interface, DR APIs, live QMP/LVM replication, automated DR scheduling and laboratory recovery features.
- Kept workflow scheduling, agents, SSH, LDAP/AD, vault, notifications and Proxmox task integrations.
- Removed new-install DR database tables while preserving historical existing database tables.
- Updated Linux/Windows agents to 0.3.45 and disabled old Linux DR service on successful Linux agent upgrade.

Historical development changes and removed experimental implementations remain available in the Git repository history. No VM, LV or external backup storage is deleted by this release.

## 0.2.0 — Foundations

The original workflow and integration foundations were introduced in version 0.2.0. More detailed historical records are in previous Git revisions.
