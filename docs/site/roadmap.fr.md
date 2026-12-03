# Couverture fonctionnelle et feuille de route

**OrigamiTasks v0.3.47-rc1 reste un ordonnanceur**, pas une suite complète de tous les connecteurs VisualCron. La page Catalogue distingue les tâches exécutables de leurs extensions futures. Le PRA Proxmox a été retiré du périmètre.

| Famille | Disponible maintenant | Principales fonctions restantes |
|---|---|---|
| Déclencheurs | Manuel, webhook, CRON, date unique, intervalle, dépendance mono-source | Fichiers, réception e-mail, SNMP, Zabbix, événements Windows, dépendances multi-sources |
| Logique | Branches, conditions, reprises, variables | Approbations, sous-workflows, parallèle, rollback, verrous |
| Données | JSON simple, CSV ↔ JSON | SQL typé, JSONPath avancé, XML/XSLT, Excel, PDF |
| Fichiers / Cloud | Fichiers confinés, SFTP, FTPS, SMTP et pièces jointes | rsync, SMB, WebDAV, S3, Azure Blob, SharePoint, compression, PGP |
| Communication | SMTP texte/HTML, Matrix simple, HTTP | Réception IMAP/POP3, Teams, Slack, Telegram, Matrix E2EE |
| Infrastructure | SSH, Ansible, agents, LDAP/AD, Proxmox | Zabbix, NetBox, GLPI, Redmine, Pure Storage, Docker/Kubernetes |
| Proxmox | Inventaire et actions VM explicites, découverte et agents de cluster | Tâches administratives supplémentaires (sans PRA) |
| Entreprise | Coffre, permissions de workflows, groupes LDAP, audit | Keycloak OIDC, RBAC par ressource, haute disponibilité, SDK et signatures |

## Développement à prioriser

**P1 — ordonnanceur fiable :** dépendances multi-sources et verrous entre jobs, suivi complet des déclenchements, approbations et annulation. Ces fonctions structurantes doivent précéder le parallélisme distribué.

**P2 — tâches et événements :** connecteurs SQL sous identités du coffre, traitement de données avancé, réception e-mail, surveillance de fichiers, Zabbix/GLPI/Redmine, compression et transferts complémentaires.

**P3 — plateforme étendue :** intégrations cloud, SSO OIDC, connecteurs additionnels, architecture haute disponibilité et catalogue de plugins.

Ces priorités indiquent un **ordre de travail**, non des fonctionnalités déjà livrées. Chaque évolution doit disposer de tests, documentation en français et anglais et déploiement contrôlé. Les agents actuels Linux et Windows sont disponibles, mais les événements natifs OS et le mTLS demeurent à développer.
