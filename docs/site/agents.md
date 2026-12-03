# Linux and Windows workflow agents

OrigamiTasks uses a single outbound HTTPS agent per host for remote workflow
execution, task results and lightweight process metrics. Configure the
publicly reachable HTTPS controller URL from **Agents Linux / Windows**
before deployment. The controller identity and TLS certificate must be
validated by every agent host.

## Roles

The **Standard** role is always on. It executes approved task actions and
reports heartbeat, version, CPU and RAM. On Linux, an optional **Proxmox**
role indicates hosts used in Proxmox inventory and administration. Windows
agents remain Standard-only and support their PowerShell task operations.

No separate disaster recovery worker or replication supervisor is installed.
The Proxmox role does not authorize autonomous VM operations.

## Deployment and updates

Administrators may deploy agents over authorized SSH with credentials from
the encrypted vault. Cluster deployment discovers Proxmox nodes, maps them
to an SSH inventory group, and validates the selected identities. It no
longer depends on site/standby assignments.

Agent upgrades keep enrollment, host identity and task history. On Linux,
the update to version 0.3.45 stops and disables the obsolete PRA-only
service after validating that the main task agent is healthy. It removes
obsolete agent helper scripts but does not touch Proxmox virtual machines,
storage or local replication journals.

Agent uninstall remains an explicit, identity-checked administrator action.
If a Linux host has a legacy PRA service, uninstall also disables it.
