# OrigamiTasks — Ordonnanceur de tâches et de workflows

![OrigamiTasks](static/logo.png)

[![CI](https://github.com/Maxime3d77/OrigamiTasks/actions/workflows/ci.yml/badge.svg)](https://github.com/Maxime3d77/OrigamiTasks/actions/workflows/ci.yml)

**OrigamiTasks** est un ordonnanceur auto-hébergé de workflows Windows et Linux.
Son périmètre : planification CRON, exécutions manuelles/webhook et dépendances entre workflows, tâches SSH/Windows,
branches conditionnelles, agents, journal d'exécution, coffre de secrets, LDAP/AD,
notifications, transformations JSON/CSV et intégrations API, notamment Proxmox VE.

La page **Catalogue des tâches** distingue désormais les blocs directement
exécutables et les fonctions des huit familles encore prévues. Elle n'affiche
plus Proxmox et les fonctions déjà intégrées comme intégralement « À développer ».

**Proxmox reste intégré pour les tâches** : découverte de clusters, inventaire de VM,
déploiement d'agents sur les nœuds, et actions explicites d'un workflow avec
autorisations et contrôles. OrigamiTasks ne réalise plus de réplication autonome
de VM, ne gère plus de VM protégées et ne fournit aucun moteur de bascule.

La transition depuis les anciennes versions ne supprime **ni les données SQLite
historiques**, ni les VM ou volumes LVM existants. L'ancien service PRA est arrêté
lors des mises à jour des agents Linux. Les disques de recette éventuels doivent
être évalués séparément avant toute suppression sur Proxmox.

## Installation rapide (Linux + Docker Compose)

Prérequis : Git, Python 3, Docker Engine avec Compose v2, systemd et un reverse proxy HTTPS.
Depuis un serveur Linux, installer dans `/opt/OrigamiTasks` :

```bash
sudo git clone https://github.com/Maxime3d77/OrigamiTasks.git /opt/OrigamiTasks
cd /opt/OrigamiTasks
sudo bash ops/bootstrap.sh
sudo docker compose up -d --build
curl -fsS http://127.0.0.1:8080/api/health
```

Conserver le mot de passe initial du compte `admin` et la clé du coffre dans un emplacement protégé.
Configurer le [reverse proxy HTTPS](docs/site/installation.fr.md#exemple-de-reverse-proxy-nginx) avant la première connexion.
Le port HTTP reste limité à la boucle locale ; le port peut être défini dans `.env` avant le démarrage.

### Activer les mises à jour depuis la console

```bash
cd /opt/OrigamiTasks
sudo bash ops/install-updater.sh
```

Ce script épingle l’origine officielle et installe ou actualise le service systemd
`origamitasks-update.service`. Il conserve les autres paramètres et les secrets.
Dans **Administration → Mises à jour**, choisir **Production (main)** ou
**Développement (dev)**, enregistrer le canal, vérifier, simuler puis installer
manuellement. Le choix est conservé en base, sans modifier `.env`.
Un retour arrière ou une divergence Git bloque l’installation.
L’accès administrateur à cette fonction est privilégié : protéger les comptes et les sauvegardes.

Pour une installation de recette, cloner avec `--branch dev` et définir
initialement `GIT_BRANCH=dev` avant le premier démarrage, ou choisir le canal
dans la console après installation. Sur une installation existante, mettre
d’abord à niveau le code et redémarrer le service hôte.

```bash
sudo systemctl status origamitasks-update.service --no-pager
sudo journalctl -u origamitasks-update.service -n 50 --no-pager
```

## Documentation — English / Français

| English | Français |
|---|---|
| [Introduction](docs/site/index.md) | [Accueil](docs/site/index.fr.md) |
| [Installation](docs/site/installation.md) | [Installation](docs/site/installation.fr.md) |
| [Configuration](docs/site/configuration.md) | [Configuration](docs/site/configuration.fr.md) |
| [Workflows](docs/site/workflows.md) | [Workflows](docs/site/workflows.fr.md) |
| [Task types](docs/site/tasks.md) | [Tâches](docs/site/tasks.fr.md) |
| [Integrations](docs/site/integrations.md) | [Intégrations](docs/site/integrations.fr.md) |
| [Proxmox tasks](docs/site/proxmox.md) | [Tâches Proxmox](docs/site/proxmox.fr.md) |
| [Agents](docs/site/agents.md) | [Agents](docs/site/agents.fr.md) |
| [Operations](docs/site/operations.md) | [Exploitation](docs/site/operations.fr.md) |
| [Security](docs/site/security.md) | [Sécurité](docs/site/security.fr.md) |
| [API](docs/site/api.md) | [API](docs/site/api.fr.md) |
| [Troubleshooting](docs/site/troubleshooting.md) | [Dépannage](docs/site/troubleshooting.fr.md) |
| [Roadmap](docs/site/roadmap.md) | [Feuille de route](docs/site/roadmap.fr.md) |
| [Changelog](docs/site/changelog.md) | [Historique](docs/site/changelog.fr.md) |

The bilingual site is built with [MkDocs](mkdocs.yml). This software is in
pre-production; validate privileged workflow actions and backup the SQLite
database and vault key before upgrades. Existing VM and storage assets are
administered separately from this orchestrator.

### Historique des exécutions

Les compteurs de la vue d’ensemble ouvrent le journal filtré et comptent toutes les exécutions non archivées accessibles. Un administrateur peut archiver ou restaurer les exécutions terminées selon les filtres appliqués (toutes les pages), après aperçu et confirmation. Les archives restent consultables, avec leurs logs, liens et dépendances ; aucune suppression physique ni remise à zéro des identifiants. Les exécutions actives sont exclues de l’archivage. L’action est auditée.

### Comptes locaux et groupes locaux

Administration → Utilisateurs & droits permet de créer des comptes indépendants du LDAP (mot de passe Argon2, rôle lecteur/opérateur/administrateur), de réinitialiser leur mot de passe ou de les désactiver sans effacer l’historique. Le dernier administrateur local actif est protégé. Les groupes locaux `local:nom` acceptent les comptes locaux et les identités LDAP déjà connues ; leur appartenance est évaluée à chaque requête. Ils sont proposés dans les sélecteurs de workflows et de formulaires. Leur nom technique est immuable ; les désactiver retire les droits associés sans supprimer les références. Le rôle LDAP reste géré dans l’annuaire. Réserver un identifiant local de secours distinct des logins LDAP.

La colonne Dernière connexion indique la date et l’heure du dernier établissement réussi d’une session interactive locale ou LDAP, affichées dans le fuseau du navigateur. Les anciennes connexions sont récupérées depuis les événements `auth.login` conservés dans le journal d’audit. En l’absence d’historique, aucune date n’est inventée. Les tentatives refusées et les requêtes d’une session existante ne modifient pas cette date.

### Authentification SSO

OpenID Connect (Keycloak), configuration chiffrée depuis Administration → Authentification SSO. Voir [configuration SSO](docs/SSO.md). Le SSO est facultatif, désactivé par défaut ; le formulaire local/LDAP reste disponible.
