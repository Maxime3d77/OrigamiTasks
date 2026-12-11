# Workflows et planification

### Déclencheur : résultat d'un autre workflow (v0.3.47-rc1)

Dans l'éditeur, choisir **Planification → Après le résultat d’un autre workflow**.
Sélectionner un workflow source, puis **Réussite** ou **Échec**. Chaque résultat
correspondant crée automatiquement une exécution du workflow dépendant, qu'il
provienne d'un lancement manuel, CRON, webhook ou d'une autre dépendance.

Le moteur enregistre la fin du run source et la mise en file du run dépendant
**dans la même transaction SQLite**. Une contrainte unique garantit qu'un run
source ne peut déclencher qu'une fois un même workflow enfant. Une exécution
dépendante contient son identifiant `source_run_id`, ainsi que les variables
`{{ var.dependency_source_job_id }}`, `{{ var.dependency_source_run_id }}`
et `{{ var.dependency_source_status }}`. Aucune sortie ou variable sensible
du parent n'est transférée implicitement.

Un administrateur doit configurer le déclencheur. Les boucles et les sources
inexistantes sont rejetées ; les chaînes sont limitées à 32 niveaux. Un
workflow source encore référencé ne peut pas être supprimé. Seuls les workflows
enfants **actifs** se déclenchent.

Ce mode gère **une source** et **un résultat** par workflow dépendant.
Le parallélisme, les dépendances multi-sources AND/OR et les approbations
ne sont pas encore implémentés.


### Rapports de fin de workflow par e-mail HTML

Dans l'éditeur d'un workflow (administrateur), section **Rapport e-mail HTML du workflow**, choisir une **connexion SMTP du coffre**, jusqu'à **5 adresses destinataires** et les événements à notifier (**réussite**, **échec** ou les deux). Les envois sont réalisés automatiquement après la fin d'une exécution manuelle, planifiée ou webhook.

L'objet indique `[OrigamiTasks] [SUCCÈS]` ou `[OrigamiTasks] [ÉCHEC]`, le nom du workflow et le numéro de l'exécution. Le mail HTML comporte le résultat, le demandeur, la date UTC et le tableau des étapes, codes de retour, tentatives et extraits d'erreur. Les secrets connus du coffre sont masqués. L'historique complet reste dans **Exécutions** ; l'échec SMTP n'altère jamais le résultat du workflow. Les opérateurs ne peuvent pas réattribuer un SMTP du coffre.

### Zoom et navigation dans le graphe

L’éditeur de workflows dispose des contrôles **−**, **＋**, **100 %**, **Adapter largeur** et **Vue globale**. Il est possible de zoomer de 8 à 250 % avec les boutons ou **Ctrl + molette**. Glisser le **fond du graphe** déplace la vue horizontalement et verticalement ; les clics sur les étapes les sélectionnent toujours. La position et le niveau de zoom sont conservés lors du passage d’une étape à une autre dans le même workflow. La zone du graphe est limitée en hauteur pour ne pas étendre toute la fenêtre.

## Modèle

Un **workflow** contient des **étapes ordonnées** avec ID unique, type, configuration JSON, condition facultative, politique de reprise et destinations `on_success`/`on_failure`. `END` termine avec succès ; `FAIL` termine en erreur. Limites : 80 étapes et 200 transitions par exécution. Une copie des étapes est sauvegardée lors de l'enfilement ; les modifications ultérieures n'affectent pas ce run.

## Formulaires de connexion et erreurs

Pour les tâches de connexion (**SMTP, SSH/SFTP, FTP/FTPS, Matrix, LDAP, HTTP et runner Ansible**), choisir en haut du formulaire **Utiliser le coffre-fort** (recommandé) ou **Configuration réseau manuelle**. Les champs réseau sont présentés uniquement dans le mode pertinent ; les champs propres à l'action restent visibles.

- **SMTP avec coffre** : sélectionner le profil SMTP (serveur, port, TLS, expéditeur et identifiants déjà configurés), puis saisir seulement le destinataire, le sujet et le corps. L'ancien hôte/port saisi dans la tâche ne remplace plus silencieusement un profil choisi en mode coffre.
- **SMTP manuel** : serveur, port, sécurité (STARTTLS, SSL direct ou relais interne non chiffré), expéditeur et message. Ce mode est prévu pour un relais **sans mot de passe**. Pour SMTP authentifié, employer le coffre.
- **SSH/SFTP/Ansible** : choisir un serveur de l'inventaire en mode coffre, ou son FQDN/port en mode manuel ; les secrets SSH restent toujours chiffrés dans le coffre.
- **API HTTP** : en mode coffre, fournir un chemin relatif à l'URL de base de la connexion API, avec jeton chiffré. En mode manuel, saisir une URL complète sans secret dans le workflow.

La planification propose **Manuel**, **Une seule fois**, **Assistant de répétition** (modèles minute / 5 minutes / heure / jour / semaine) ou **Cron avancé**. Seuls les champs du mode choisi sont visibles. Une exécution unique n'affiche aucune option de répétition.

Pour gérer un échec, utiliser le bouton **« ＋ Si échec »** sur une étape : il ajoute une nouvelle tâche reliée automatiquement à la branche rouge `on_failure`. Par défaut, la récupération termine en **FAIL** pour **conserver l'alerte d'échec du workflow** ; changer explicitement la sortie de la tâche de récupération en `END` pour marquer une véritable reprise réussie. On peut insérer d'autres étapes dans la branche à l'aide des liaisons.

## Configuration des connexions et des branches d'échec

Les étapes **SMTP, SSH/SFTP, FTP/FTPS, HTTP, Matrix, LDAP et runner Ansible** proposent désormais **Connexion du coffre** (recommandée) ou **Paramètres réseau manuels**. Seuls les champs correspondants sont affichés.

Pour une tâche **E-mail / SMTP**, le mode **coffre** propose uniquement la connexion SMTP et le destinataire, le sujet, le corps et les pièces jointes : l'hôte, le port, TLS et l'expéditeur viennent du coffre. Les anciens paramètres techniques cachés ne prennent pas le dessus. Le mode **manuel** expose hôte, port, sécurité (STARTTLS, SSL direct ou relais interne sans TLS), expéditeur et message. Il convient à un relais **sans authentification** ; pour des identifiants SMTP, utiliser le coffre. Les mots de passe ne sont jamais stockés dans une tâche.

Les tâches **SSH/SFTP/Ansible** utilisent une identité SSH du coffre et soit un serveur d'inventaire, soit un FQDN manuel. Une tâche HTTP peut utiliser une URL de base et un token du coffre avec un chemin relatif, ou une URL complète en mode manuel.

Les modes de planification sont **Manuel**, **Une fois**, **Assistant de répétition** (1/5/10/15/30 minutes, heure, jour, semaine et durée personnalisée) et **Cron avancé**. Seuls les champs du mode choisi s'affichent.

Pour gérer une erreur, cliquer sur **« ＋ Si échec »** dans l'étape : une nouvelle tâche est reliée directement à `on_failure`. La branche termine par défaut en **FAIL**, pour conserver la visibilité de l'échec après notification ou nettoyage. Relier explicitement à `END` si la récupération doit réellement rendre le workflow réussi.

## Exemple : embranchement après sauvegarde

1. **Sauvegarder** (`ssh` sur un runner Linux dédié), `on_success: notify_ok`, `on_failure: notify_fail`.
2. **notify_ok** (`matrix` dans une room exploitation), avec `on_success: END`.
3. **notify_fail** (`email` à l'astreinte), avec `on_success: FAIL` afin de conserver le statut d'échec du workflow.

L'éditeur permet de créer les blocs et de relier les branches. Variables disponibles : `{{ run.id }}`, `{{ var.ticket }}`, `{{ steps.backup.output }}` (ID d'étape exact). Ne jamais mettre les secrets dans les variables.

## Déclencheurs

- **Manuel :** un opérateur autorisé clique sur Exécuter.
- **Une seule fois :** choisir une date/heure locale et un fuseau ; le workflow ne se réenfile pas après le déclenchement.
- **Répéter :** toutes les N minutes, heures, jours ou semaines (par exemple toutes les 5 minutes ou toutes les heures).
- **Cron avancé :** expression à 5 champs et fuseau IANA pour les fréquences personnalisées.
- **Webhook :** token propre au workflow créé par un administrateur ; les événements peuvent transmettre des variables JSON. Ne pas mettre le token dans une URL ou des logs publics.

**Non disponibles :** jonctions DAG parallèles, surveillance des fichiers et Event Logs, réception IMAP, approbation humaine native, ordonnanceur HA distribué.

## Dossiers, groupes et connexions

Le menu **Workflows** contient une arborescence : **Gérer** ouvre les dossiers pour créer des sous-dossiers, renommer ou supprimer un dossier, et sélectionner le dossier d'un workflow. Les workflows d'un dossier supprimé sont **déplacés vers son parent**, jamais effacés.

Dans **Nouveau workflow**, sélectionner **Déclenchement** : **Manuel**, **Une seule fois**, **Répéter à intervalle**, ou **Cron avancé**. Les horaires sont saisis dans le fuseau indiqué (par défaut Europe/Paris) et persistés en UTC. Une tâche déclenchée à intervalle ne rejoue pas automatiquement toutes les occurrences manquées pendant un arrêt du serveur. Le cron peut cibler des jours précis, contrairement aux intervalles.

Les ACL **Lecture / Exécution / Modification** ouvrent une fenêtre **Rechercher** dans les groupes existants de l'annuaire (y compris les groupes OpenLDAP `posixGroup` / `memberUid`). Le compte LDAP de lecture doit avoir accès à `LDAP_GROUP_BASE_DN`. Si la connexion LDAP est indisponible, seuls les groupes déjà connus sont proposés et un avertissement apparaît ; vérifier ces choix avant sauvegarde.

Les blocs **SSH**, **SFTP** et **Ansible** disposent d'un sélecteur de serveur enregistré dans **Administration → Serveurs & groupes SSH**. L'identité SSH du coffre est réutilisable sur plusieurs cibles. Les groupes organisent et filtrent la liste des serveurs ; ils ne déclenchent pas automatiquement une exécution sur tous leurs membres. Les paramètres de tâche `host` et `port` demeurent pour compatibilité avec les anciens workflows.

Les profils de connexion stockent désormais aussi les paramètres du protocole. Dans un bloc SMTP, le serveur, le port, la sécurité et l’authentification sont repris automatiquement du coffre ; les champs de tâche sont facultatifs lorsqu’un profil complet est choisi. Les tâches d’annuaire peuvent utiliser la configuration LDAP d’administration par défaut.

Pour les blocs utilisant une connexion, **Rechercher / gérer** ouvre le coffre depuis la tâche. Il est possible de **sélectionner**, **créer**, **modifier**, **cloner** ou **supprimer** une connexion. Les valeurs secrètes ne sont jamais réaffichées ; modifier une connexion en laissant un champ sensible vide préserve sa valeur. **Créer depuis la tâche** stocke également les secrets dans le coffre chiffré, puis référence leur identifiant dans le workflow — aucun mot de passe en clair dans `steps_json`. La suppression d'une connexion référencée par un workflow ou un datacenter est refusée.

## Reprises et idempotence

Jusqu'à cinq reprises par étape, avec timeout plafonné par `MAX_STEP_SECONDS`. Toute reprise peut répéter des effets : envoyer un message, relancer une VM, etc. Privilégier l'idempotence, des identifiants de transaction et la vérification de l'état cible. Après redémarrage non propre, les runs en cours sont marqués `interrupted` et ne sont pas relancés automatiquement.

## Accès

L'administrateur gère les workflows, le coffre et les datacenters. L'opérateur exécute/édite uniquement selon les ACL de groupe ; le lecteur consulte uniquement. L'opérateur ne peut pas attribuer un nouveau credential ni modifier les étapes Proxmox, mais un script éditable avec des credentials existants reste privilégié.

### Historique des versions
Les administrateurs peuvent ouvrir Historique sur une carte workflow, comparer une révision à la définition actuelle et la restaurer. Les workflows existants reçoivent une version initiale automatiquement. L’enregistrement publie immédiatement ; la restauration conserve les ACL actuelles et désactive le workflow jusqu’à vérification. Les références du coffre sont conservées, pas son contenu déchiffré. La suppression du workflow supprime son historique. Le mode brouillon n’est pas encore disponible.

### Reprise d’une exécution en échec
Un administrateur peut reprendre une étape en échec terminal depuis un point de reprise enregistré. Une nouvelle exécution liée conserve les variables et résultats précédents ; tout retour vers une étape déjà réussie est bloqué. Le workflow doit rester actif, avec étapes et notifications inchangées. Seuls les échecs enregistrés après cette mise à jour, avec branche d’échec terminale et contexte inférieur ou égal à 2 Mio, sont éligibles. Les exécutions du portail, interrompues et reprises en double sont exclues. Les workflows dépendants ne sont pas déclenchés automatiquement par une reprise. Vérifier les effets distants partiels avant confirmation.

### Vue planification
La rubrique Planification prévoit les workflows actifs à déclenchement horaire sur 6 heures à 7 jours, selon les droits de consultation. Filtres par dossier, nom/tag et type, résultats paginés et nombre de déclenchements par heure. La prévision est en lecture seule et plafonnée à 20 000 occurrences ; les totaux tronqués sont des minima. Les déclenchements manuels, dépendances et webhooks sont exclus. Les chiffres estiment les lancements, pas la durée ni la concurrence réelle. Les échéances en retard apparaissent une fois puis sont projetées à partir de maintenant.

### Permissions de dossier et droits effectifs
Les administrateurs peuvent attribuer des droits additifs par utilisateur ou groupe sur les dossiers ; les descendants les héritent et un champ vide ne révoque pas les droits parents. Le renommage conserve les droits de dossier et la suppression les retire. Dans Utilisateurs & droits, le simulateur évalue tous les workflows pour un compte enregistré, y compris les comptes désactivés, le rôle global et les droits directs ou hérités. Les groupes LDAP et SSO reflètent la dernière identité enregistrée et les groupes locaux actuels, pas une interrogation directe de l’annuaire. Le simulateur n’usurpe aucune identité et ne lance aucun workflow.

L’éditeur de permissions de dossier propose désormais des sélecteurs multiples avec recherche des utilisateurs et groupes, les droits directs nommés et les droits hérités en lecture seule avec le chemin parent. Seuls les administrateurs globaux peuvent déplacer un workflow, car son déplacement peut modifier les droits hérités.

### Historique des modifications des droits
La page Utilisateurs & droits enregistre les modifications directes des ACL de dossier et de workflow avec auteur, date, identités ajoutées et retirées. Cet historique débute avec cette version et ne reconstitue pas les modifications anciennes ni toutes les modifications indirectes des accès. L’autorisation et la capture d’une exécution manuelle partagent une transaction en base ; cet endpoint n’accepte ni variables de lancement fournies par l’appelant ni remplacement d’identifiants du coffre.

### Admission des exécutions
Les administrateurs configurent 1 à 8 exécutions simultanées dans le journal, avec prévention facultative du chevauchement d’un même workflow (activée par défaut). Une priorité de -10 à 10 ordonne les exécutions admissibles, dans l’ordre d’arrivée à priorité égale. Les workflows partageant un nom de ressource non vide ne peuvent pas s’exécuter simultanément ; la ressource prise est conservée pendant l’exécution active. Les exécutions bloquées restent en attente sans bloquer les autres tâches admissibles. Les politiques s’appliquent à la prise en charge, sans rétroactivité. Une file de haute priorité continuellement occupée peut retarder les tâches moins prioritaires. Les limites couvrent les workflows du contrôleur, pas les processus distants indépendants.
