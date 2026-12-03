# Proxmox VE integration for workflow tasks

OrigamiTasks connects to Proxmox VE via a dedicated, vault-backed API credential.
Under **DC Proxmox**, configure each cluster or standalone Proxmox node, its HTTPS
endpoint, TLS validation settings and its authorized API token. The control plane
performs resource discovery and inventory without modifying Proxmox storage.

## Discovery

The **Discover nodes/VMs** action lists Proxmox nodes, QEMU virtual machines,
Linux containers and storage resources. Use name/VMID search, resource-type
filters, sorting and pagination to find specific assets. These operations are
read-only and do not initiate guest power actions.

## Workflow actions

The `proxmox` task adapter supports inventory by default and explicitly
approved guest start, shutdown or reboot actions when enabled by the
administrator. All operations require a configured credential and a matching
node/VM identity. The optional Linux agent role named **Proxmox** facilitates
the cluster inventory and managed SSH agent deployment; it is not a VM
replication worker.

## Removed capabilities

OrigamiTasks no longer includes autonomous VM replication, a protected-VM
registry, disaster recovery simulations or promotion workflows. Those functions
have been removed from the application and its agents. Existing Proxmox
virtual machines and storage volumes are untouched by this code cleanup.

If the database contains old standby-VM registrations, the Proxmox workflow
adapter still refuses starting those known legacy replicas as a safety
precaution. This does not block normal task automation on other guests.
