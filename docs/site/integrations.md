# Integrations

## Matrix / Element

1. Create a dedicated Matrix bot and join it to an **unencrypted** room.
2. Create an administrator-managed Matrix bot profile in Vault with the HTTPS homeserver and access token.
3. Use **Test** to validate the token and optionally room membership or send a test message.
4. Add a `matrix` step, select the vault profile, enter the full room ID or alias, and compose the message. No .env changes are needed.

Messages are sent via `PUT /_matrix/client/v3/rooms/{room}/send/m.room.message/{txn}` with deterministic transaction IDs. **No E2EE, encrypted attachments or interactive approvals yet.** Retry may still encounter room permission errors.

### Rich messages

Choose **Rich text (Markdown)** in a Matrix step. The toolbar inserts bold, italic, strikethrough, code, links, lists, quotations, line breaks and emoji. Preview does not contact Matrix or expand workflow variables.

```markdown
**{{ job.name }}**

✅ **Run completed**
**Run:** [#{{ run.id }}]({{ run.url }})
**Status:** {{ run.status }}
**Duration:** {{ run.duration }}

🔗 [Execution logs]({{ run.url }})
📁 [Workflow]({{ job.url }})
```

The success and failure template buttons insert Markdown messages with both links and `{{ run.status }}`. This is the latest non-Matrix step result (`SUCCESS`, `FAILED`, or `RUNNING` before any business step), not the yet-unknown final workflow status. `{{ last.status }}` is the latest completed step result, including Matrix. Attach notifications directly to the relevant success/failure edges; end failure notifications at `FAIL` when the workflow must retain failure status.

Direct links use `{{ run.url }}` and `{{ job.url }}` (alias `{{ workflow.url }}`). They use the console HTTPS origin configured in the Matrix step, or the agent connection settings. Execution links open the corresponding logs; workflow links open the editor if permitted or a read-only summary otherwise. Authentication and existing permissions remain required. Add links to existing messages using the toolbar button.

Existing workflows retain plain text. Rich delivery uses `org.matrix.custom.html` with a plain-text alternative; raw HTML and Markdown images are not rendered. Workflow variables still work. Rendering may vary by Matrix client.

The Matrix message field **?** button lists variables and inserts the selected token, including workflow step results. Step output substitutions are bounded excerpts; avoid sending sensitive output to rooms.

## Ansible

Ansible console output is stored after each attempt, up to 8 MiB per step. Larger logs retain the beginning and end with a truncation marker. Run details provide a preview and a text download with the same access checks. The Ansible mode selector is exclusive (real, check, syntax or list hosts). Check mode may still make changes if a playbook forces `check_mode: false`. The console displays common ANSI colors and filters lines by text in live or stored logs. Load a large log in full before searching its entire retained content. Partial output is retained on SSH timeout; the live console refreshes every second with the latest 128 KiB during Ansible execution. Known vault values are redacted across SSH chunk boundaries. Live data is temporary; the final log is retained. Never print playbook secrets (use no_log).

Use a **dedicated SSH runner**, not the API container, with Ansible installed. Without an explicit working directory, the original `/opt/origamitasks/ansible/playbooks/` and `/opt/origamitasks/ansible/inventories/` layout remains supported. For an existing repository, set the absolute remote `workdir` and relative or absolute playbook and inventory paths. Optional `ansible_binary` selects an absolute ansible-playbook executable, `load_profile` loads the remote user profile, and `timeout` controls the deadline within the server limit. `syntax_check` and `list_hosts` are exclusive alternatives to `check`. Enter the host limit without `-l`. Git synchronization remains a separate SSH step. Register its verified SSH host key and service credential. Workflow step `ansible` accepts `playbook` and `inventory`, `limit`, `extra_vars` JSON, and `check` for dry-run. Restrict runner's user, filesystem access and sudo policy.

Example configuration:

```json
{"host":"runner.example.org","playbook":"linux/patch.yml","inventory":"prod/hosts.yml",
 "limit":"webservers","check":true,"extra_vars":{"reboot":false},"credential_id":4}
```

## Email / SMTP

In the **Vault**, create an **SMTP** connection with server/FQDN, port (typically 587 STARTTLS, 465 implicit SSL or 25 for an internal relay), transport security, optional SMTP authentication, login/password and default sender. Credentials are encrypted. **Test** opens a dedicated wizard: connection/TLS/authentication by default, or an optional **real test email** with recipient, subject and body. Its **Message-ID** helps locate the received message; SMTP acceptance alone is not proof of inbox delivery. SMTP authentication without TLS is rejected.

In an **Send email** workflow step, select that vault profile and enter recipients, subject and body. The step can leave host, port and sender empty to inherit the vault configuration; advanced task-level overrides remain available. SMTP supports an optional HTML alternative (`html_body`) and up to ten attachments (`attachments`) totalling 10 MB from `data/transfers`. Advanced templating, IMAP triggers and S/MIME are not yet available.

## HTTP and file transfer

HTTP REST calls support headers, bearer token and request body. FTP defaults to FTP over TLS. SFTP authenticates over strict known-host SSH and transfers only into/out of `data/transfers`. For large or untrusted transfers, use an isolated runner.

## Proxmox

See [Proxmox task integration](proxmox.md) for inventory, authorization and approved workflow operations.

The destination is approved **per admin-managed profile**: a step cannot redirect the bot token to a different homeserver. Only root HTTPS origins are allowed (no URL path, query, user information). Loopback/special endpoints and redirects are rejected. Supported TLS ports are 443, 8443, and 8448.

`{{ run.duration }}` is elapsed workflow time excluding queue wait and measured before Matrix delivery; `{{ run.duration_seconds }}` is the numeric equivalent. Stop (requires run permission) cancels queued tasks or requests cancellation of active runs. Ansible requires `python3` on the Linux runner: the invocation has an isolated process group receiving TERM then KILL. Delay steps are interruptible; other adapters wait for the current step to finish. Cancellation prevents subsequent steps, retries and dependencies; completed changes are not rolled back and remote commands may continue. Check the log and runner if remote stop is unconfirmed.

Both Matrix templates start with `{{ job.name }}` (alias `{{ workflow.name }}`), the workflow name snapshotted at enqueue time. Markdown delivery treats the name as literal text. Previously saved messages are not overwritten automatically.

### Zabbix inbound remediation
In Administration → Zabbix create a rule for an exact trigger ID, select a workflow, set cooldown (900 seconds recommended), and explicitly enable. Copy the one-time token. Configure a Zabbix webhook media type to POST HTTPS to `/api/hooks/zabbix/{id}` with `X-Origami-Zabbix-Token` and JSON string fields `trigger_id`, `event_id`, `event_value` (TRIGGER.ID, EVENT.ID, EVENT.VALUE macros). PROBLEM (1) is processed; OK (0) ignored. Duplicate events and events during cooldown or an active run are permanently suppressed. Only numeric identifiers enter the workflow variables `zabbix_event_id` and `zabbix_trigger_id`. No automatic acknowledgment or Zabbix API feedback in this version. Test a nondestructive workflow before enabling; protect tokens and restrict network access.
