# Self-Service — initial release

Administrators publish forms attached to existing workflows. Users and LDAP/local groups have separate form permissions, even with viewer role. The form only exposes labels and allowed choices, not scripts or credentials. All inputs are mandatory selections from administrator-defined choices; optional reason is stored as request metadata and never interpolated into commands.

## Example

Create a form for an Ansible workflow, bind a field named target to the Ansible step's host limit, and enter approved inventory host names (one per line). Optionally add an execution-mode field with choices check, syntax_check, list_hosts, execute. For a first test allow only syntax_check and list_hosts. The host list is curated, not discovered dynamically: verify actual Ansible inventory names and aliases. Ansible patterns and all/ungrouped are rejected. Admins must ensure choices do not correspond to wider inventory groups. Other existing steps remain unchanged.

SSH: bind a host choice to a manual SSH target (existing approved host key and fixed credential required), and optionally bind a service choice to a Linux SSH step containing exactly systemctl restart {{ var.service }} or sudo -n systemctl restart {{ var.service }}. The field key must match. No free-text commands or arbitrary script interpolation. For normal workflow launches, use a fixed safe script or a separate workflow if this template requires the portal.

Only Matrix message bodies may receive form values via {{ var.target }} (replace target with field key). Reason is never substituted. The original workflow is not modified: the queued execution stores a snapshot with approved values. Scheduled and normal launches remain unchanged. Portal runs do not trigger downstream dependency workflows in this initial version.

The portal lists only authorized forms and the user's own latest 100 requests. Owners can request cancellation. Complete log access is opt-in per form, subject to current form permissions; logs can contain sensitive data. Workflow ACLs continue to apply independently. Editing workflow steps or notification settings invalidates publication until an administrator reviews and saves the form again. Deleting a form revokes portal log access but retains the request history. Approval workflows, dynamic inventory discovery, multi-select, unrestricted input types, and scheduling via forms are not part of this release.

The form editor provides searchable multi-select user and group pickers. Users come from existing local and previously authenticated LDAP accounts; groups include known memberships and the configured LDAP group search. A directory group can authorize future LDAP users even before their first login. Existing saved selections remain removable even when not returned by the current search. The picker changes only the form draft until it is saved.
