# Security and authorization

OrigamiTasks is an **automation control plane**. Running a script is a powerful privilege even if the browser never reveals the credential. Treat all users with edit access to privileged workflows as privileged on those targets.

## Current safeguards

- Argon2 password hashing, session cookies `HttpOnly; Secure; SameSite=Strict`, CSRF verification, login throttling.
- LDAP group role mapping, per-job ACLs for view/run/edit, administrator-only vault and datacenter management.
- Encrypted secret payloads (Fernet), TLS verification for LDAP, Matrix and Proxmox, persistent SSH host-key pinning (automatic first use, changed keys rejected).
- Disabled local script execution by default; isolated host updater instead of a privileged Git command in the web application.
- Controlled transfer root and maximum log length. Known credential values are redacted from displayed logs (not an absolute guarantee).

## Known limits

- A workflow editor may exfiltrate a secret implicitly through script output/network behavior on an execution target.
- There are not yet scoped vault grants, per-tenant worker isolation, MFA/OIDC, certificate-backed agents or a HA audit store.
- Arbitrary user-configured HTTP endpoints can access networks reachable from the application container. Use egress firewall policies and trusted operators.
- Proxmox VM power actions are off by default and are not a substitute for safe DR fencing.
- Backup/restore and upgrade rollback must be tested before production.

Credential editing and cloning are server-side operations: existing secret values never return to the browser. Credentials referenced by a task or datacenter cannot be deleted. Creating credentials from a workflow step still encrypts them in the vault and stores only the credential ID in the workflow.

LDAP/AD administration settings are encrypted in SQLite; service-account passwords are never returned to the browser. The LDAP test performs read-only searches. SMTP testing never sends mail, verifies TLS certificates, and rejects unencrypted password authentication. Only administrators can test outbound connections; restrict their destinations with an egress firewall.

LDAP/AD settings saved via the admin UI are encrypted in SQLite. LDAP tests perform read-only bind/search operations and never return service credentials. SMTP tests do not send mail, verify TLS certificates and reject authentication without TLS. Only administrators can run connection tests; enforce network egress restrictions.

Credential tests are administrator-only and audited. **By default**, they do not execute remote commands or send messages. Explicit opt-in allows a real SMTP email, a Matrix room message, or only the fixed read-only `whoami` command over SSH. No file transfers or directory modifications are performed. Message sending is limited to one destination and throttled to once per 30 seconds per profile; SMTP acceptance is not delivery proof. FTP without TLS does not transmit credentials. Generic API diagnostics require an explicit allow-list (`CONNECTION_TEST_ALLOWED_HOSTS`) and use GET only, without following redirects. A successful HTTP status is not a universal proof of token validity. Network egress restrictions are still necessary.

## Recommended deployment controls

Dedicated management VLAN, upstream allow-lists, no Docker socket mounts, TLS termination, mandatory code review, restricted SSH principals, no administrator/root service account for routine jobs, protected Git branch, audited production updates, secrets rotation and immutable external audit log.

See the detailed [security threat model](https://github.com/Maxime3d77/OrigamiTasks/blob/main/docs/SECURITY.md).

## Agent and directory task security

Preview agents use distinct revocable, long-lived tokens (no mTLS yet); enrollment tokens are single-use and expire after 15 minutes. Remote provisioning pins host keys on first use by default and rejects later changes; an allow-list still restricts target hosts. The `strict` SSH policy requires manual host-key approval. The Windows scheduled task runs as SYSTEM; Linux runs unprivileged. Script execution is still privileged trusted automation.

LDAP/AD writes are disabled by default, confined by base DN, TLS certificate validation and explicit step approval. Use least-privilege service credentials, a test directory and external domain controller audit logs.


## Bulk agent deployments and LDAP TLS

Bulk agent provisioning requires an administrator session, explicit approval and an encrypted SSH vault identity. Every host must appear in `AGENT_DEPLOY_ALLOWED_HOSTS`. The durable per-host queue never automatically replays interrupted installs. API results and audit logs do not reveal passwords, private keys or raw installation output.

LDAP upload accepts only **public CA certificates** in PEM or DER with restricted file access. TLS certificate verification cannot be disabled in the UI. Manual workflow network settings must never store plaintext passwords or tokens.


### SSH first-use trust and its security boundary

`SSH_HOST_KEY_POLICY=accept-new` accepts and durably stores new SSH server public keys in the application volume; mismatches remain blocked. First-use trust is vulnerable to an attacker present on that initial connection. For sensitive administrative networks, use `SSH_HOST_KEY_POLICY=strict` and verify host fingerprints out of band. User private keys remain separate from host keys.

### Exceptional LDAPS/STARTTLS certificate validation override

Prefer installing the **issuing public CA** instead of a server-leaf certificate. A CRT file may contain the LDAP server leaf rather than a CA. For exceptional troubleshooting only, a host administrator can set ALLOW_INSECURE_LDAP_TLS=true in .env and restart the container, then explicitly check and save the LDAP certificate-verification bypass under Administration → LDAP. **Warning:** transport remains encrypted, but the remote LDAP server is not authenticated: an active network attacker may intercept directory credentials. This exception also affects LDAP login, tests and directory workflows. Disable it as soon as the proper CA is installed.


### Workflow permissions
Administrators bypass workflow ACLs. Operators and viewers require an explicit group or individual user-ID grant. Reading, running, editing metadata, viewing logs and cancellation are configurable; editing implies execution, and any grant allows workflow visibility. Existing group ACLs keep their implicit log and cancellation permissions until an administrator saves explicit permissions. Executable steps, schedules and activation are administrator-only, as are vault access and ACL changes. Portal form permissions remain independent.
