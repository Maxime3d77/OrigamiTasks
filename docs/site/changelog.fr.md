# Historique des versions

## 0.3.45-rc1 — Ordonnanceur uniquement

- Suppression de l'interface VM protégées, des API PRA, du moteur QMP/LVM, des exécutions planifiées de reprise et des fonctions de recette liées à la réplication.
- Conservation de l'ordonnanceur, des workflows, agents, SSH, LDAP/AD, coffre, notifications et tâches Proxmox.
- Aucune nouvelle table PRA pour les nouvelles installations ; les tables historiques existantes restent en place sans suppression des données.
- Agents Linux et Windows 0.3.45. Après vérification du service standard, la mise à jour Linux désactive l'ancien service spécifique PRA.

Aucune VM, aucun LV et aucun stockage externe n'est supprimé par cette version. Le détail des développements antérieurs reste accessible dans l'historique Git.

## 0.2.0 — Fondations

La version 0.2.0 a introduit les fondations de l'ordonnanceur, des tâches et des intégrations. Les révisions Git précédentes conservent l'historique détaillé.
