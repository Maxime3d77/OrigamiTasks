# Changelog

## 0.3.45-rc1 — Orchestrator-only

- Removed the protected-VM interface, DR APIs, live QMP/LVM replication, automated DR scheduling and laboratory recovery features.
- Kept workflow scheduling, agents, SSH, LDAP/AD, vault, notifications and Proxmox task integrations.
- Removed new-install DR database tables while preserving historical existing database tables.
- Updated Linux/Windows agents to 0.3.45 and disabled old Linux DR service on successful Linux agent upgrade.

Historical development changes and removed experimental implementations remain available in the Git repository history. No VM, LV or external backup storage is deleted by this release.

## 0.2.0 — Foundations

The original workflow and integration foundations were introduced in version 0.2.0. More detailed historical records are in previous Git revisions.
