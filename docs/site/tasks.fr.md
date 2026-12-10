# Référence des tâches disponibles (v0.3.46-rc1)

Cette page liste les **adaptateurs réellement intégrés**, pas toute la liste VisualCron. La configuration de chaque étape accepte de nombreuses chaînes interpolées.

| Type | Paramètres | Précisions |
|---|---|---|
| `agent` | `agent_id`, `action`, `script` / `service`, `timeout`, `approved` | Agent Linux/Windows sortant en HTTPS, lectures et opérations encadrées. |
| `directory` | `action`, `uri`, `base_dn`, `target_dn`, `group_dn`, `credential_id`, `attributes`, `approved` | LDAP/AD, recherche, comptes, groupes, mots de passe, écritures encadrées. |
| `ssh` | `host`, `port`, `platform=linux/windows`, `script`, `credential_id`, `timeout` | Empreinte hôte vérifiée ; Windows via PowerShell encodé. |
| `shell` | `script`, `timeout` | Exécution locale **désactivée** par défaut. |
| `powershell` | `script`, `timeout` | `pwsh` local, désactivé par défaut. |
| `ansible` | `host`, `credential_id`, `playbook`, `inventory`, `limit`, `extra_vars`, `check` | Appelle `ansible-playbook` sur un runner SSH dédié. |
| `matrix` | `homeserver`, `room_id`, `message`, `credential_id` | Message en clair avec un bot ; pas de support E2EE. |
| `email` | `host`, `port`, `ssl`, `from`, `to`, `subject`, `body`, `credential_id` | SMTP STARTTLS ou TLS, texte ou `html_body` facultatif et jusqu’à 10 pièces jointes / 10 Mo depuis transfers/. |
| `http` | `method`, `url`, `headers`, `body`, `credential_id` | Token Bearer possible. Hôtes à considérer de confiance. |
| `ftp` | `host`, `port`, `direction`, `local_path`, `remote_path`, `credential_id` | FTPS par défaut, FTP clair sur autorisation explicite. |
| `sftp` | `host`, `port`, `direction`, `local_path`, `remote_path`, `credential_id` | Chemins locaux confinés au dossier transferts. |
| `proxmox` | `datacenter_id`, `action=inventory/start/shutdown/reboot`, `node`, `vmid` | Actions VM conditionnées par verrou global et confirmation. |
| `file` | `action=list/read/write/copy/move/mkdir/delete`, `path`, `source`, `content` | Limité à `data/transfers` ; delete exige `approved=true`. |
| `data` | `action=json_select/json_pretty/csv_to_json/json_to_csv`, `input`, `path`, `delimiter` | Traitement JSON/CSV natif, sans exécution de code ; résultats réutilisables via `{{ steps.ID.output }}`. |
| `set_variable` | `name`, `value` | Variable pendant l'exécution. |
| `delay` | `seconds` | Pause de 300 secondes maximum. |

## Exemple JSON

```json
{"type":"matrix","name":"Notifier l'exploitation","id":"matrix1",
 "config":{"homeserver":"https://matrix.example.org","room_id":"!ops:example.org",
 "message":"Sauvegarde {{ run.id }} terminée","credential_id":2},
 "on_success":"END","on_failure":"FAIL","retries":1}
```

**Credentials :** références numériques au coffre, jamais de valeur en clair. `ssh` vérifie strictement les clés hôtes. SMTP `ssl=true` correspond à TLS implicite, `ssl=false` à STARTTLS. FTP `allow_plaintext=true` n'est utilisable qu'en cas de nécessité. Pour Proxmox, `inventory` est en lecture seule ; les autres actions sont soumises à deux validations.

## Tâches LDAP / Active Directory

Les identifiants de service doivent être dans le Coffre-fort (`username` = bind DN, `password` = mot de passe). Connexion `ldaps://` ou `ldap://` avec `starttls=true`, contrôle de certificat et `LDAP_CA_CERT` facultatif. Les DN doivent rester sous `base_dn`, et les recherches utilisent une valeur exacte échappée.

Actions : `search`, `get_user`, `create_user`, `modify_user`, `group_add`, `group_remove`, `enable_user`, `disable_user`, `unlock_user`, `reset_password`. Pour `create_user`, `attributes` contient du JSON (ex. `{"cn":"Alice Exemple","sn":"Exemple","sAMAccountName":"aexemple"}`), les comptes AD sont créés désactivés. `reset_password` utilise un **secret distinct** du coffre dans `password_credential_id` avec `password` de 12 caractères au moins, jamais le mot de passe en clair dans le workflow. LDAPS est obligatoire.

Toutes les écritures nécessitent **ALLOW_DIRECTORY_WRITES=true**, une case **approved=true**, un compte de service aux droits limités et une recette sur annuaire de test. Seuls les attributs usuels de profil sont modifiables. Voir [Sécurité](security.md).

## Traitements JSON et CSV

Le bloc `data` transforme une chaîne ou la sortie d’une étape précédente. Pour lire `items[0].name`, utiliser `action=json_select`, `path=items.0.name` et le contenu JSON dans `input`. Les modes `json_pretty`, `csv_to_json` et `json_to_csv` sont également disponibles ; `delimiter` accepte `comma`, `semicolon` ou `tab`. Le CSV comporte une ligne d’en-tête et au plus 1000 lignes et 100 colonnes. Les entrées ne dépassent pas 100 Ko ; les sorties respectent la taille maximale des journaux. Le chemin de sélection est volontairement simple, ce n’est **pas** un moteur JSONPath complet.

Les étapes SSH et Ansible partagent la console en direct (128 Kio les plus récents, actualisation chaque seconde), les couleurs ANSI et un journal final téléchargeable limité à 8 Mio par tentative. Sous Linux, l’annulation SSH tente d’arrêter le groupe de processus de la commande si Python 3 est disponible ; sous Windows, le canal SSH est fermé. Vérifiez toujours les opérations distantes après une annulation ou un délai dépassé. Certains programmes mettent leurs sorties en tampon.
