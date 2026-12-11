# Intégrations

## Matrix / Element

1. Créer un bot Matrix dédié et le joindre à une room **non chiffrée**.
2. Dans **Coffre-fort → Connexions → Nouvelle connexion → Matrix · Bot**, enregistrer le **homeserver HTTPS** (par exemple `https://matrix.example.org`) et le jeton du bot. Seul un administrateur peut gérer cette connexion.
3. Cliquer sur **Tester**, vérifier `whoami`, puis éventuellement l'appartenance à la room et l'envoi explicite d'un message.
4. Ajouter un bloc `matrix` au workflow, choisir **cette connexion du coffre**, puis indiquer le `room_id` complet (`!room:server`) et le message. L'URL du serveur provient du coffre. **Aucune modification de `.env` n'est nécessaire.**

L'envoi utilise `PUT /_matrix/client/v3/rooms/{room}/send/m.room.message/{txn}`, avec identifiant de transaction déterministe. **Pas encore de chiffrement E2EE, pièces jointes chiffrées ou approbation interactive.** Les permissions de la room doivent permettre au bot d'envoyer.

### Messages enrichis

Dans un bloc Matrix, sélectionner **Texte enrichi (Markdown)**. La barre d'outils insère le gras, l'italique, le barré, le code, les liens, les listes, les citations, les sauts de ligne et les emojis. Le bouton **Aperçu du message** ne contacte pas Matrix et ne résout pas les variables.

Exemple : 

```markdown
**{{ job.name }}**

✅ **Exécution terminée**
**Exécution :** [#{{ run.id }}]({{ run.url }})
**Statut :** {{ run.status }}
**Durée :** {{ run.duration }}

🔗 [Logs de l’exécution]({{ run.url }})
📁 [Workflow]({{ job.url }})
```

Les boutons **Modèle réussite** et **Modèle échec** insèrent des messages Markdown avec les deux liens et `{{ run.status }}`. Cette variable indique le dernier résultat d’une étape hors Matrix (`SUCCESS`, `FAILED`, ou `RUNNING` avant toute étape métier), pas le statut final encore inconnu. `{{ last.status }}` indique le résultat de la dernière étape terminée, Matrix comprise. Placer les notifications directement sur les branches réussite/échec de l’opération à notifier ; une notification d’échec doit se terminer par `FAIL` si le workflow doit rester en échec.

Les liens directs utilisent `{{ run.url }}` et `{{ job.url }}` (alias `{{ workflow.url }}`). Ils utilisent l’URL HTTPS de la console renseignée dans la tâche Matrix, ou celle des paramètres de connexion des agents. Le lien d’exécution ouvre le journal correspondant ; le lien workflow ouvre l’éditeur si autorisé, sinon une fiche en lecture seule. La connexion et les droits habituels restent requis. Les anciens messages peuvent être complétés avec le bouton **Liens workflow / exécution**.

Le format simple reste celui des workflows existants. L'envoi enrichi utilise `org.matrix.custom.html` avec une alternative texte ; le HTML brut et les images Markdown ne sont pas rendus. Les variables de workflow restent disponibles. Le rendu peut varier selon le client Matrix.

Le bouton **?** du champ Matrix liste les variables disponibles et insère la variable choisie dans le message, y compris les résultats des étapes du workflow. Les sorties de tâches sont des extraits bornés : éviter d’envoyer des données sensibles dans les salons.

## Ansible

La console Ansible est conservée à la fin de chaque tentative, jusqu’à 8 Mio par étape. Au-delà, le début et la fin sont conservés avec un marqueur de troncature. Le journal reste accessible dans les exécutions, avec un aperçu et un téléchargement texte soumis aux mêmes droits. Le choix du mode Ansible est exclusif (réel, simulation, syntaxe ou liste des hôtes). La simulation ne garantit pas l’absence de modifications si le playbook impose `check_mode: false`. La console affiche les couleurs ANSI usuelles et permet de filtrer les lignes par texte, dans le direct ou le journal conservé. Pour un grand journal, charger sa version complète avant de rechercher dans la totalité du texte. Les journaux partiels sont conservés en cas de timeout SSH ; une console en direct actualisée toutes les secondes affiche les derniers 128 Kio disponibles pendant Ansible. Elle masque les valeurs du coffre connues, y compris si elles chevauchent plusieurs paquets SSH. Les données en direct sont temporaires ; le journal final reste conservé. Ne jamais afficher de secrets provenant du playbook (utiliser no_log).

Installer Ansible sur un **runner SSH dédié**, jamais dans le conteneur API. Sans répertoire de travail explicite, les anciens chemins `/opt/origamitasks/ansible/playbooks/` et `/opt/origamitasks/ansible/inventories/` sont conservés. Pour un dépôt existant, renseigner `workdir` (chemin absolu du dépôt distant), puis le playbook et l’inventaire relatifs ou absolus. `ansible_binary` permet de choisir un exécutable absolu ansible-playbook, `load_profile` charge le profil distant et `timeout` règle le délai dans la limite du serveur. `syntax_check` et `list_hosts` sont des modes de vérification exclusifs de `check`. Saisir la limite sans le préfixe `-l`. La synchronisation Git reste une étape SSH séparée. Déclarer le fingerprint SSH et le credential du compte de service. Le bloc `ansible` accepte `playbook`, `inventory`, `limit`, `extra_vars` JSON, et `check` pour la simulation. Restreindre sudo et les accès du compte runner.

Exemple :

```json
{"host":"runner.example.org","playbook":"linux/patch.yml","inventory":"prod/hosts.yml",
 "limit":"webservers","check":true,"extra_vars":{"reboot":false},"credential_id":4}
```

## Email / SMTP

Dans **Coffre-fort**, créer une connexion **SMTP** : serveur/FQDN, port (587 STARTTLS, 465 SSL/TLS direct ou 25 pour un relais interne), protocole de sécurité, activation ou non de l'authentification, identifiant/mot de passe si besoin et expéditeur par défaut. Les secrets sont chiffrés. Le bouton **Tester** ouvre un assistant : contrôle de connexion sans envoi par défaut, ou option **Envoyer un e-mail de test** avec destinataire, objet et contenu. Le test retourne un **Message-ID** pour retrouver le mail reçu ; l'acceptation SMTP n'atteste pas de la remise dans la boîte. L'authentification est interdite sans TLS.

Dans le bloc workflow **Envoyer un email**, sélectionner cette connexion puis renseigner les destinataires, le sujet et le corps. Hôte, port et expéditeur peuvent être laissés vides pour réutiliser le coffre. Les champs techniques de la tâche restent disponibles pour des surcharges explicites. En v0.2, les emails acceptent un corps texte, un corps HTML facultatif (`html_body`) et des pièces jointes (`attachments`) limitées à 10 fichiers / 10 Mo dans `data/transfers`. Les modèles avancés, les emails entrants IMAP et le chiffrement S/MIME sont prévus.

## HTTP et transferts

Les appels HTTP REST acceptent en-têtes, bearer token et corps. FTP est chiffré TLS par défaut. SFTP utilise SSH à clé hôte vérifiée et n'accède qu'à `data/transfers` côté application. Prévoir un runner isolé pour les transferts volumineux ou non fiables.

## Proxmox

Voir [Proxmox et reprise d'activité](proxmox.md) pour la découverte, les autorisations et la réplication.

La destination Matrix est autorisée **par connexion administrée** : le token ne sera jamais utilisé vers un homeserver différent, même si une tâche tente de surcharger son URL. Seules les origines HTTPS racine sont acceptées (sans chemin, paramètres ou identifiants dans l'URL). Les adresses locales/spéciales et les redirections sont refusées. Ports TLS autorisés : 443, 8443 et 8448.

La variable `{{ run.duration }}` indique la durée écoulée depuis le début du workflow, hors attente dans la file et avant l’envoi Matrix ; `{{ run.duration_seconds }}` donne le nombre de secondes. Le bouton Arrêter (droits d’exécution requis) annule les tâches en attente ou demande l’arrêt des tâches actives. Pour Ansible, le runner Linux doit disposer de `python3` : le processus de cette invocation est isolé et reçoit TERM puis KILL. Les étapes d’attente sont interruptibles ; les autres types attendent la fin de l’étape active. Aucune nouvelle étape, tentative ou dépendance n’est lancée après annulation ; les modifications déjà effectuées ne sont pas annulées et les commandes distantes peuvent continuer. Vérifier le journal et le runner si l’arrêt distant n’est pas confirmé.

Les modèles Matrix de réussite et d’échec commencent par `{{ job.name }}` (alias `{{ workflow.name }}`), le nom enregistré au lancement de l’exécution. Le nom est affiché comme texte littéral en Markdown ; les messages déjà enregistrés ne sont pas modifiés automatiquement.

### Zabbix — remédiation entrante
Administration → Zabbix : créer une règle par identifiant de trigger, choisir un workflow, régler la temporisation (900 secondes conseillé) et activer explicitement. Copier le jeton affiché une seule fois. Configurer un média webhook Zabbix pour envoyer une requête POST HTTPS à `/api/hooks/zabbix/{id}` avec l’en-tête `X-Origami-Zabbix-Token` et un corps JSON contenant les chaînes `trigger_id`, `event_id`, `event_value` (macros Zabbix TRIGGER.ID, EVENT.ID, EVENT.VALUE). Les événements PROBLEM (1) sont traités ; OK (0) ignorés. Les doublons et les événements reçus pendant la temporisation ou une exécution active sont ignorés définitivement. Seuls les identifiants numériques sont transmis aux variables `zabbix_event_id` et `zabbix_trigger_id`. Aucun acquittement ni retour API Zabbix automatique dans cette version. Tester sur un workflow non destructif avant activation. Protéger les jetons et limiter l’accès réseau au webhook.
