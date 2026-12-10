# Available task reference (v0.3.46-rc1)

This page lists **implemented adapters**, not all VisualCron features. All task settings are entered in the step configuration; most strings support variable interpolation.

| Type | Core settings | Notes |
|---|---|---|
| `agent` | `agent_id`, `action`, `script` / `service`, `timeout`, `approved` | Linux/Windows outbound agent; read only by default, scripts/services gated. |
| `directory` | `action`, `uri`, `base_dn`, `target_dn`, `group_dn`, `credential_id`, `attributes`, `approved` | LDAP/AD search/users/groups/password tasks; writes gated. |
| `ssh` | `host`, `port`, `platform=linux/windows`, `script`, `credential_id`, `timeout` | Host fingerprint must be known; Windows uses encoded PowerShell. |
| `shell` | `script`, `timeout` | Local execution **disabled** by default. |
| `powershell` | `script`, `timeout` | Local `pwsh`, disabled by default. |
| `ansible` | `host`, `credential_id`, `playbook`, `inventory`, `limit`, `extra_vars`, `check` | Invokes `ansible-playbook` on a dedicated SSH runner. |
| `matrix` | `homeserver`, `room_id`, `message`, `credential_id` | Plain Matrix messages using bot token; no E2EE. |
| `email` | `host`, `port`, `ssl`, `from`, `to`, `subject`, `body`, `credential_id` | SMTP with STARTTLS or TLS; plain text or optional `html_body` plus up to 10 attachments / 10 MB from transfer storage. |
| `http` | `method`, `url`, `headers`, `body`, `credential_id` | Uses request-level bearer token. Treat endpoints as trusted. |
| `ftp` | `host`, `port`, `direction`, `local_path`, `remote_path`, `credential_id` | FTPS default; unencrypted FTP opt-in. |
| `sftp` | `host`, `port`, `direction`, `local_path`, `remote_path`, `credential_id` | Local paths confined to transfer storage. |
| `proxmox` | `datacenter_id`, `action=inventory/start/shutdown/reboot`, `node`, `vmid` | Power actions require global gate and per-step approval. |
| `file` | `action=list/read/write/copy/move/mkdir/delete`, `path`, `source`, `content` | Confined to `data/transfers`; delete requires `approved=true`. |
| `data` | `action=json_select/json_pretty/csv_to_json/json_to_csv`, `input`, `path`, `delimiter` | Built-in JSON/CSV processing, no code execution; chain outputs with `{{ steps.ID.output }}`. |
| `set_variable` | `name`, `value` | Sets a per-run variable. |
| `delay` | `seconds` | Sleeps up to 300 seconds. |

## Example JSON configuration

```json
{"type":"matrix","name":"Notify operations","id":"matrix1",
 "config":{"homeserver":"https://matrix.example.org","room_id":"!ops:example.org",
 "message":"Backup run {{ run.id }} completed","credential_id":2},
 "on_success":"END","on_failure":"FAIL","retries":1}
```

**Credentials** are numeric references to entries stored in Vault, never cleartext values. `ssh` uses strict SSH host-key verification. SMTP `ssl=true` is implicit TLS, `ssl=false` uses STARTTLS. FTP `allow_plaintext=true` must be explicitly set for insecure legacy endpoints. A Proxmox `inventory` action is read-only; its destructive/power-related operations are separately gated.

## LDAP / Active Directory tasks

Directory service credentials must be stored in Vault (`username` = bind DN, `password` = password). Connect using `ldaps://` or `ldap://` + `starttls=true`, with certificate validation and optional `LDAP_CA_CERT`. Restrict all target DNs to the `base_dn` and search only by exact escaped lookup values.

Actions: `search`, `get_user`, `create_user`, `modify_user`, `group_add`, `group_remove`, `enable_user`, `disable_user`, `unlock_user`, `reset_password`. For `create_user`, `attributes` is a JSON object, e.g. `{"cn":"Alice Example","sn":"Example","sAMAccountName":"aexample"}`; AD accounts are created disabled. `reset_password` uses a **different Vault secret** specified by `password_credential_id` containing `password` (at least 12 characters), never an inline password. LDAPS is mandatory for AD reset.

All writes require **ALLOW_DIRECTORY_WRITES=true**, per-step **approved=true**, an appropriately limited service account and a laboratory verification. The adapter only permits routine profile attribute changes, not arbitrary protected account attributes. See [Security](security.md).

## JSON and CSV tasks

The `data` adapter transforms a literal string or the output of a previous step. To read `items[0].name`, set `action=json_select`, `path=items.0.name` and provide JSON through `input`. Supported actions include `json_pretty`, `csv_to_json`, and `json_to_csv`, with `delimiter` set to `comma`, `semicolon`, or `tab`. CSV requires a header and supports up to 1000 rows and 100 columns. Inputs are capped at 100 KB, and output cannot exceed the configured workflow-log size. The key/index path syntax is intentionally limited; this is **not** a full JSONPath implementation.

SSH and Ansible steps share the live console (last 128 KiB, refreshed every second), ANSI rendering and a downloadable final log bounded to 8 MiB per attempt. SSH cancellation on Linux attempts to stop the command's process group if Python 3 is available; on Windows the SSH channel is closed. Always verify remote operations after cancellation or timeout. Programs may buffer their own output.
