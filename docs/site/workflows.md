# Workflows and scheduling

### Trigger after another workflow completes (v0.3.47-rc1)

In the editor, choose **Schedule → After another workflow completes**.
Select an upstream workflow and either **Success** or **Failure**. Each
matching run completion automatically queues an execution of the child,
including when the source was manually run, scheduled, webhook-triggered
or itself dependency-triggered.

Source run completion and child queueing are stored **in one SQLite
transaction**, with a unique source-run/child key for at-most-once queueing.
The child run records `source_run_id` and exposes
`{{ var.dependency_source_job_id }}`, `{{ var.dependency_source_run_id }}`,
and `{{ var.dependency_source_status }}`. Parent outputs, variables and
secrets are **not** automatically inherited.

Only administrators can configure dependencies. Nonexistent sources and
cycles are rejected, with a chain depth limit of 32. A referenced source
cannot be deleted until its children are reconfigured. Disabled children
are not triggered.

This is a **single-source/single-result** trigger, not a parallel DAG,
multi-source AND/OR dependency, or approval engine.


### Per-workflow HTML email completion reports

In the workflow editor (administrator only), use **HTML email report** to choose an encrypted SMTP vault profile, up to **5 recipients** and which events trigger a report (**success**, **failure** or both). Reports are dispatched once after a manual, scheduled, or webhook-triggered execution finishes.

The subject shows `[OrigamiTasks] [SUCCÈS]` or `[OrigamiTasks] [ÉCHEC]`, workflow name and run ID. The HTML/plaintext email includes status, requester, UTC completion timestamp, per-step names, attempts, exit codes, and redacted error snippets. Full logs remain in **Runs**, and SMTP delivery failures never alter the workflow status. Operators cannot reassign vault SMTP profiles.

### Zoom and navigation in the workflow graph

The editor provides **−**, **＋**, **100%**, **Fit width**, and **Overview** controls. Zoom ranges from 8% to 250%, with buttons or **Ctrl + mouse wheel**. Drag the **graph background** to pan horizontally/vertically; clicking a node still selects the step. Zoom and scroll position persist when switching steps within the same workflow. The graph has a bounded viewport so it never stretches the whole editor window.

## Data model

A **job** contains ordered **steps**; each step has a unique ID, type, JSON configuration, optional condition, retry policy and `on_success`/`on_failure` target. `END` exits successfully; `FAIL` terminates with failure. Up to 80 steps and 200 graph transitions are accepted per run. The engine snapshots steps when a run is queued, preserving that run against later edits.

## Connection-source forms, scheduling and error recovery

Connection steps (**SMTP, SSH/SFTP, FTP/FTPS, Matrix, LDAP, HTTP and Ansible runner**) now offer **Use vault connection** (recommended) versus **Manual network configuration**. Only the relevant endpoint fields are shown; action-specific inputs remain visible.

- **Vault SMTP:** select an SMTP profile with host, port, TLS, sender and credentials already saved; specify only recipient, subject and body. Stale task-level SMTP host overrides are ignored when vault mode is explicitly selected.
- **Manual SMTP:** supply host, port, transport security (STARTTLS / implicit SSL / unencrypted internal relay), sender and message. No plaintext login/password is permitted; use the vault for authenticated SMTP.
- **SSH/SFTP/Ansible:** vault mode uses a server inventory selection; manual mode uses a typed FQDN/port. The SSH identity remains in the encrypted vault in both cases.
- **HTTP API:** vault mode uses the stored base URL and token plus a step-specific relative path; manual mode uses a full URL without embedding any password.

Scheduling choices are **Manual**, **Once**, **Repeat using assistant** (minute / five minutes / hourly / daily / weekly presets) and **Advanced cron**. Inactive schedule fields are hidden; **Once** shows no interval controls.

Click **Add on failure** on a step to insert a new task automatically connected to its red `on_failure` branch. By default the recovery path ends in **FAIL** so a failed workflow remains observable; explicitly connect the recovery task to `END` when recovery should make the run successful. Additional steps can be chained via branch targets.

## Vault/manual connection modes and failure recovery

**SMTP, SSH/SFTP, FTP/FTPS, HTTP, Matrix, LDAP and Ansible runner** steps now offer **Use vault connection** (recommended) or **Manual network settings**. Only the selected source's relevant connection fields are displayed.

For **email / SMTP**, vault mode displays the SMTP profile and the task-specific recipients, subject, body and attachments. Host, port, TLS and sender come from the vault, and hidden legacy overrides no longer take precedence. Manual mode shows host, port, transport security (STARTTLS, implicit TLS or unencrypted internal relay), sender and message. Manual SMTP is intended for relays **without authentication**; use the vault for credentials. Passwords are never stored in a workflow.

**SSH/SFTP/Ansible** steps use a vault SSH identity and either an inventory host or a manually entered FQDN. HTTP steps can use a vault base URL/token with a relative path or a manually entered full URL.

Scheduling modes are **Manual**, **Once**, **Repeat using assistant** (minute, 5/10/15/30 minutes, hourly, daily, weekly or custom) and **Advanced cron**. Inactive schedule controls are hidden.

Click **Add on failure** on a step to insert a new task wired to `on_failure`. Its default completion is **FAIL** to preserve failure visibility after notifying or cleanup. Explicitly change the recovery task's success target to `END` if recovery should make the overall run successful.

## Example: branch after a backup

1. **Run a backup** (`ssh` to a dedicated Linux runner); define `on_success: notify_ok`, `on_failure: notify_fail`.
2. **notify_ok** (`matrix` to an operations room), with `on_success: END`.
3. **notify_fail** (`email` to on-call), with `on_success: FAIL` so the job still registers as failed.

The editor can insert tasks and connect branches. Use template variables such as `{{ run.id }}`, `{{ var.ticket }}` or `{{ steps.backup.output }}` (step ID specific). Never embed credentials into templates.

## Triggers

- **Manual:** a permitted user clicks Run.
- **Once:** specify a local date/time and timezone. The workflow runs once and is not re-enqueued after firing.
- **Interval:** repeat every N minutes, hours, days, or weeks (for example every 5 minutes).
- **Advanced cron:** a five-field cron expression and IANA time zone for complex frequencies.
- **Webhook:** administrators generate a per-job token; inbound events can pass JSON variables. Keep tokens out of URLs, chat logs and public documentation.

**Not yet available:** parallel DAG joins, event-log/file watchers, IMAP triggers, native human approval gates and distributed high-availability scheduling.

## Folder tree, groups and secure connections

The **Workflows** page offers a persistent hierarchical folder explorer. Choose **Manage** to add subfolders, rename folders, delete folders and assign a workflow to a folder. Deleting a folder **moves its jobs to its parent**; it never deletes those jobs.

In **New workflow**, choose the **Trigger**: **Manual**, **Once**, **Repeat at interval**, or **Advanced cron**. Local dates use the specified timezone (default Europe/Paris) and are stored as UTC. Missed interval ticks during an outage are not backfilled automatically. Use cron, rather than intervals, for weekday-specific schedules.

**View / Run / Edit** permission groups can be selected via a searchable LDAP group picker, including OpenLDAP `posixGroup` / `memberUid`. The LDAP bind account needs read access to `LDAP_GROUP_BASE_DN`. When LDAP is unavailable, the UI warns and falls back to locally known groups.

**SSH**, **SFTP** and **Ansible runner** workflow steps can choose an SSH server registered under **Administration → SSH servers & groups**. The same vault SSH identity may be reused with multiple hosts. Groups organize/filter targets and never silently fan out a workflow across all group members. Legacy task-level `host` and `port` settings are retained for compatibility.

Vault connection profiles now also store protocol settings. SMTP steps can inherit the host, port, security and authentication from the selected vault profile, leaving task-level technical fields optional. Directory steps can default to central LDAP administration settings.

For steps requiring credentials, **Search / manage** opens the vault without leaving the workflow. Administrators can **select, create, edit, clone or delete** a connection. Secret values are never re-displayed; empty sensitive fields keep existing values when editing. **Create from a step** still encrypts the credential in the vault and stores only its ID in the workflow — no plaintext secret in `steps_json`. Referenced credentials cannot be deleted until the reference is removed.

## Retry, timeout and idempotency

Each step can retry at most five times and set a timeout bounded by `MAX_STEP_SECONDS`. Retries can repeat side effects (sending a message, restarting a VM); design idempotent steps, use unique transaction IDs and verify target state. Following an unclean process restart, running jobs become `interrupted` rather than silently replaying effects.

## Role-based access

Admins manage jobs, vault and datacenters. Operators may run/edit jobs only when job group ACL permits it; a viewer can read permitted jobs. An operator cannot assign a new vault credential or modify Proxmox steps; nevertheless a workflow editor running scripts with existing credentials has significant privileges.

### Revision history
Administrators can open History on a workflow card, compare a saved revision with the current definition, and restore it. Existing workflows receive an initial snapshot automatically. Saves publish immediately; restoration preserves current ACLs and disables the workflow until reviewed. Vault references are saved, not decrypted vault contents. Deleting a workflow deletes its revision history. Drafts are not yet supported.

### Resume a failed execution
Administrators can resume a terminal failed step from a saved execution checkpoint. A new linked run retains the previous variables and step results; a graph edge returning to a previously successful step is blocked. The workflow must remain enabled and its steps and notifications unchanged. Only failures recorded after this upgrade, with a terminal failure edge and a checkpoint under 2 MiB, are supported. Portal runs, interrupted runs and duplicate resumes are excluded. Dependent workflows are not automatically triggered by a resumed run. Review partial remote effects before confirming.

### Planning overview
The Planning page forecasts enabled time-based workflows over 6 hours to 7 days, respecting workflow visibility permissions. Filter by folder, name/tag and schedule type, with paginated results and hourly trigger counts. The forecast is read-only and capped at 20,000 occurrences; truncated totals are lower bounds. Manual, dependency and webhook triggers are excluded. Counts estimate dispatches, not runtime or actual concurrency. Overdue schedules are shown once and projected from now.

### Folder permissions and effective access
Administrators can grant additive user or group permissions on folders; descendants inherit them, and empty child grants do not deny parent access. Folder renames preserve folder grants, while deletion removes them. In Users & rights, the permissions simulator evaluates all workflows for a selected stored account, including disabled accounts, global roles, direct and inherited grants. LDAP and SSO groups reflect the last stored identity plus current local memberships, not a live directory query. The simulator never impersonates the account or executes workflows.

Folder permission editing now provides searchable multi-select user and group pickers, named direct grants and read-only inherited grants with their parent path. Only global administrators may move a workflow, because a move can change its inherited access.

### Permission change history
The Users & rights page records direct folder and workflow ACL edits with actor, timestamp, added and removed principals. This history starts with this release and does not reconstruct older changes or record every indirect access change. Manual run authorization and execution snapshot creation share a database transaction; no caller-supplied variables or credential overrides are accepted by that endpoint.

### Execution admission
Administrators configure 1–8 concurrent executions in the execution journal, with optional per-workflow overlap prevention (enabled by default). A workflow priority from -10 to 10 orders eligible queued runs, FIFO within a priority. Workflows sharing a nonempty resource name cannot run concurrently; the claimed resource is retained for the active run. Blocked runs stay queued and do not block unrelated eligible runs. Policies apply at claim time, not retroactively. A continually busy high-priority queue can delay lower-priority runs. Limits cover controller workflows, not independently running remote processes.
