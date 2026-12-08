# Historique des versions

## 0.3.48-rc1 — Matrix entièrement administrable depuis le coffre

- L'URL HTTPS du homeserver Matrix et son jeton sont enregistrés directement dans **Coffre-fort → Matrix** ; l'enregistrement administrateur autorise cette destination pour le test et les workflows.
- Suppression du prérequis `MATRIX_ALLOWED_HOSTS` dans le `.env` ; aucune modification de configuration serveur ni redémarrage après ajout d'une connexion.
- Validation stricte HTTPS, interdiction des URL de destination différentes du coffre, ports limités et refus des adresses locales/spéciales.
- Tests whoami, appartenance et envoi de message conservés ; tests de sécurité et d'intégration ajoutés.


## 0.3.47-rc1 — Dépendances entre workflows

- Déclenchement après la réussite ou l’échec d'un autre workflow depuis l'éditeur de planification.
- Exécution dépendante enregistrée atomiquement avec la fin du run source ; doublons empêchés par index SQLite.
- Traçabilité de l'exécution source, variables de contexte non sensibles, refus des boucles et profondeur bornée.
- Configuration réservée aux administrateurs et suppression d'une source référencée refusée.
- Une seule source et un seul résultat par workflow enfant ; parallélisme et dépendances multi-sources restent à développer.


## 0.3.46-rc1 — Catalogue réaliste et données JSON/CSV

- Le catalogue montre, pour chacune des huit familles, les fonctionnalités disponibles et celles restant à développer ; plus de carte Proxmox faussement présentée comme entièrement indisponible.
- Ajout du type de tâche `data` : sélection de chemin JSON simple, mise en forme JSON, conversion CSV vers JSON et JSON vers CSV.
- Entrées et sorties limitées, sans `eval` ni accès réseau. Résultats réutilisables dans les étapes suivantes.
- Tests unitaires et intégration à l'éditeur de workflows. PRA toujours exclu.

## 0.3.45-rc1 — Ordonnanceur uniquement

- Suppression de l'interface VM protégées, des API PRA, du moteur QMP/LVM, des exécutions planifiées de reprise et des fonctions de recette liées à la réplication.
- Conservation de l'ordonnanceur, des workflows, agents, SSH, LDAP/AD, coffre, notifications et tâches Proxmox.
- Aucune nouvelle table PRA pour les nouvelles installations ; les tables historiques existantes restent en place sans suppression des données.
- Agents Linux et Windows 0.3.45. Après vérification du service standard, la mise à jour Linux désactive l'ancien service spécifique PRA.

Aucune VM, aucun LV et aucun stockage externe n'est supprimé par cette version. Le détail des développements antérieurs reste accessible dans l'historique Git.

## 0.2.0 — Fondations

La version 0.2.0 a introduit les fondations de l'ordonnanceur, des tâches et des intégrations. Les révisions Git précédentes conservent l'historique détaillé.
