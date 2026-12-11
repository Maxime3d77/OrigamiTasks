# Exploitation, mises à jour et restauration

## Santé et diagnostic

```bash
curl -fsS http://127.0.0.1:8080/api/health
docker compose ps
docker compose logs --tail=200 -f origamitasks
```

Consulter l'historique et l'audit dans l'interface. Conserver **une seule instance API** : le scheduler mémoire et la file SQLite ne supportent pas une architecture HA multi-instances.

## Mise à jour Git depuis le web

L'écran **Mises à jour** envoie une demande `check` ou `apply` enregistrée en base ; aucun `git pull` n'est lancé dans le conteneur API. Le service hôte indépendant `ops/update-worker.py` réalise les opérations Git limitées. Installer le service avec `sudo bash ops/install-updater.sh` depuis `/opt/OrigamiTasks`, puis choisir le canal Production (main) ou Développement (dev) dans la console. Tester en préproduction.

**Recette :** branche Git protégée, commit relu, CI verte, sauvegarde de la base et du `.env`/clé de coffre, vérification, application en PP, tests et déploiement en PROD. Pas de mise à jour automatique d'une référence inconnue ou de workflows sans approbation.

## Sauvegarde

Arrêter proprement ou utiliser l'API **backup cohérent** de SQLite ; copier seulement `.db` pendant que WAL est actif peut être incomplet. Sauvegarder `data/`, transferts/known_hosts si besoin, `.env`, TLS et une copie **séparée protégée** de `VAULT_KEY`. Ne jamais exposer ces archives publiquement.

Exemple avec services arrêtés :

```bash
docker compose down
sudo tar -czf /root/origamitasks-backup-$(date +%F).tar.gz data .env
sudo chmod 600 /root/origamitasks-backup-*.tar.gz
docker compose up -d
```

## Restauration et rollback

1. Arrêter les services, conserver le diagnostic et l'état défaillant.
2. Vérifier l'intégrité des sauvegardes et récupérer la **bonne** clé Fernet.
3. Restaurer les données et paramètres, respecter UID/GID ; revenir au dernier tag Git testé.
4. Reconstruire/redémarrer, vérifier l'API, se connecter et lancer un workflow non destructif.
5. Examiner les exécutions interrompues avant reprise : des effets peuvent déjà avoir eu lieu.

## Supervision

Contrôler API health, redémarrages, espace disque, échecs, ancienneté des runs en file, LDAP, expiration tokens et disponibilité des intégrations. L'export Zabbix/Prometheus est prévu ; temporairement, interroger health et centraliser les journaux hôte.


### Releases GitHub et précontrôle de mise à jour dans le navigateur

Le workflow GitHub Actions .github/workflows/release.yml crée automatiquement une **prérelease** pour un tag vX.Y.Z-rcN, ou une **release stable** pour un tag vX.Y.Z, après vérification stricte de la version, tests Python/JavaScript et documentation EN/FR. Le tag doit être poussé explicitement sur un commit révisé ; les commits ordinaires ne créent aucune release.

Sur l’hôte Docker, `sudo bash ops/install-updater.sh` installe le service `origamitasks-update.service`. Il utilise un accès privilégié à Docker et au dépôt Git ; réserver cette fonction aux administrateurs autorisés. L’origine est épinglée à l’URL officielle. Le canal est enregistré en SQLite ; GIT_BRANCH ne sert que de valeur initiale. La page Mises à jour affiche le heartbeat du worker. Un canal en retard ou divergent ne peut pas être installé.

Le bouton « Tester la mise à jour (simulation) » vérifie la source Git épinglée, le fast-forward, la configuration Docker Compose et l'accès au répertoire de données **sans merger, installer ni redémarrer**. Cette simulation ne garantit ni le succès d'une mise à jour réelle, ni la possibilité de revenir en arrière après migration de schéma. La sauvegarde et la recette restent nécessaires.


### Sauvegarde chiffrée depuis la console
Administration → Sauvegardes permet à un administrateur de créer et télécharger un export SQLite cohérent, vérifié par quick_check puis chiffré avec Fernet et la VAULT_KEY existante. Limite de base : 128 Mio. Conserver une copie indépendante de la clé et du .env, indispensables à la récupération. Les fichiers de transfert, known_hosts et paramètres hôte ne sont pas exportés. Les archives restent sur le volume data/secure-backups. La planification quotidienne est facultative, désactivée initialement, avec heure, fuseau IANA et rétention de 1 à 365 archives automatiques (30 par défaut). Le scheduler traite une seule occurrence manquée au redémarrage, sans rafale. La rétention intervient uniquement après un export automatique réussi ; les archives manuelles ne sont jamais supprimées. L’historique des tentatives et la prochaine échéance sont visibles dans la console. La restauration web n’est pas encore disponible. Pour restaurer, arrêter tous les services accédant à SQLite, sauvegarder l’état actuel et déchiffrer hors ligne avec la clé correspondante ; vérifier la base avant remplacement, puis démarrer sur une version compatible.

### Vérifier une archive avant récupération
Le bouton Vérifier authentifie et déchiffre l’archive avec la clé actuelle, contrôle intégrité et références SQLite, et affiche les nombres de workflows, utilisateurs, connexions, exécutions et révisions. Aucune base active n’est remplacée. Pour une récupération hors ligne, utiliser une instance de recette isolée, avec la même clé, sans accès aux cibles de production ; arrêter le moteur et le service hôte avant remplacement. Les sauvegardes peuvent contenir des tâches en attente et des planifications actives. Une restauration automatisée n’est pas encore proposée.

### Importer une archive téléchargée
Administration → Sauvegardes → Importer une sauvegarde accepte les fichiers .fernet authentifiés avec la VAULT_KEY actuelle. Le fichier est vérifié avant stockage sous un nouveau nom généré par le serveur. L’import ne modifie pas la base active et les archives importées ne sont pas supprimées par la rétention automatique. Limite de fichier : 256 Mio ; limite SQLite déchiffrée : 128 Mio. Adapter si nécessaire la limite de requête du reverse proxy.

### Restauration hors ligne depuis la console
Après mise à jour, redémarrer une fois le service hôte (`systemctl restart origamitasks-update.service`) pour charger le nouveau worker. Restaurer vérifie les archives locales ou importées et exige de saisir RESTAURER. Arrêter les workflows et opérations agents actifs au préalable. Le worker arrête le conteneur, crée une sauvegarde de sécurité chiffrée, prépare et migre une base temporaire, invalide les sessions, interrompt les tâches en attente, désactive workflows, règles Zabbix et planification des sauvegardes, remplace SQLite puis redémarre le conteneur. Un échec de redémarrage déclenche une tentative de retour arrière. Conserver la clé d’origine et une sauvegarde indépendante ; tester en recette avant production. Les effets externes déjà réalisés ne peuvent pas être annulés.

### Verrou de maintenance pendant la restauration
Tant qu’une demande de restauration ou une base de retour arrière existe, les opérations API (hors health) et les nouvelles prises en charge des files sont suspendues. Un worker interrompu pendant une restauration tente de récupérer la base précédente au lieu de rejouer la restauration. Une base de retour arrière restante maintient le verrou pour inspection sur l’hôte. Redémarrer le service de maintenance après cette mise à jour. L’import autorise désormais sa limite documentée de 256 Mio ; les limites du proxy restent applicables.

### Copie de sauvegarde externe NFS
Monter un export NFS dédié sur l’hôte dans `/mnt/origamitasks-backups` et donner au compte du service de maintenance les droits d’écriture. Configurer séparément le montage persistant sur l’hôte ; l’application ne monte pas de partage et n’accepte pas de chemin hôte arbitraire. Redémarrer le service de maintenance après mise à jour. Activer les copies externes dans Administration → Sauvegardes. Les nouveaux exports manuels et planifiés sont mis en file ; Copier NFS permet de copier les archives existantes. Le worker contrôle le montage NFS exact, copie les fichiers chiffrés sans écrasement et vérifie SHA-256. Les copies en attente ou échouées sont protégées de la rétention locale ; relancer manuellement après correction du stockage. La rétention distante est indépendante et doit être configurée côté stockage. SFTP n’est pas encore disponible. Tester le montage réel avant de se fier à cette copie.

### Copie externe SFTP
Dans Administration → Sauvegardes, activer SFTP, sélectionner une connexion SSH dédiée du coffre avec hôte et authentification, puis renseigner un répertoire distant absolu existant. Approuver auparavant la clé d’hôte SSH indépendamment via l’interface d’approbation existante. SFTP impose la vérification stricte de la clé, même si les autres tâches SSH utilisent TOFU. Les archives manuelles et planifiées sont mises en file indépendamment de NFS. Les transferts utilisent un fichier temporaire, une relecture SHA-256 et un renommage SFTP standard sans écrasement. Les copies échouées sont protégées de la rétention locale et peuvent être relancées manuellement. Gérer les droits et la rétention distante sur la destination. Modifier la destination SFTP invalide les anciens états de copie. Tester avec un compte dédié et restreint avant de compter sur le stockage distant.

### Notifications et gestion locale des sauvegardes
Configurer les alertes Matrix facultatives avec une connexion Matrix du coffre et un salon. Les échecs sont signalés et les réussites sont facultatives ; les anciens résultats ne sont pas rejoués à l’activation. Les notifications sont envoyées au mieux, sans relance automatique après échec. La page affiche la capacité du volume, l’espace libre et la taille des archives. Un avertissement apparaît sous 10 % ou 512 Mio libres et la création vérifie l’espace temporaire. Les administrateurs peuvent supprimer les archives locales sauf la dernière et celles en transfert actif ou en attente. Les copies distantes ne sont pas supprimées. Les quotas configurables ne sont pas encore inclus.
