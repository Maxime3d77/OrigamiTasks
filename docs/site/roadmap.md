# Feature coverage and roadmap

**OrigamiTasks v0.3.47-rc1 is a workflow scheduler**, not a comprehensive clone of all VisualCron connectors. The Task Catalogue distinguishes runnable adapters from future enhancements. Proxmox disaster recovery is no longer in scope.

| Family | Available | Main missing capabilities |
|---|---|---|
| Triggers | Manual, webhook, cron, once, interval, single-source dependency | File changes, incoming mail, SNMP, Zabbix, Windows events, multi-source joins |
| Logic | Branches, conditions, retries, variables | Approvals, subflows, parallelism, rollback, locking |
| Data | Basic JSON extraction/formatting and CSV ↔ JSON | Native SQL, advanced JSONPath, XML/XSLT, Excel, PDF |
| File / Cloud | Confined local files, SFTP, FTPS, SMTP attachments | rsync, SMB, WebDAV, S3, Azure Blob, SharePoint, archive and PGP |
| Messaging | SMTP plain/HTML, Matrix plaintext, HTTP | IMAP/POP3, Teams, Slack, Telegram, Matrix E2EE |
| Infrastructure | SSH, Ansible, Linux/Windows agents, LDAP/AD, Proxmox | Zabbix, NetBox, GLPI, Redmine, Pure Storage, Docker/Kubernetes |
| Proxmox | Inventory, approved VM power actions, discovery, cluster agent deployment | Additional explicit administrative task actions (no DR) |
| Enterprise | Encrypted vault, workflow ACL, LDAP groups, audit | Keycloak OIDC, resource RBAC, high availability, plugin SDK, signatures |

## Suggested priority

**P1 — reliable scheduler:** multi-source dependencies, concurrency locks, safe approvals, cancellations and execution tracking. These foundations take precedence over distributed parallel DAGs.

**P2 — native adapters and events:** SQL connectors using managed credentials, richer structured data, incoming mail, file watchers, Zabbix/GLPI/Redmine, compression and additional transfer protocols.

**P3 — extended platform:** cloud integrations, OIDC SSO, additional connectors, high-availability architecture and an extensible plugin catalog.

Priorities describe a development order, not delivered capabilities. All changes require tests, EN/FR documentation and controlled rollout. Linux and Windows agents already exist; native OS event triggers and mTLS are still planned.
