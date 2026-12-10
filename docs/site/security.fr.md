# Sécurité et autorisations

OrigamiTasks est un **poste de pilotage d'automatisation**. Exécuter du code reste un privilège important même si le navigateur ne voit jamais le credential. Un éditeur de scripts privilégiés est privilégié sur les cibles correspondantes.

## Protections actuelles

- Hash Argon2, cookie `HttpOnly; Secure; SameSite=Strict`, contrôle CSRF et limitation des connexions.
- Rôles par groupe LDAP, ACL par workflow lecture/exécution/édition ; coffre et datacenters réservés aux admins.
- Coffre chiffré Fernet, TLS vérifié pour LDAP/Matrix/Proxmox, clés SSH mémorisées à la première connexion et changements refusés.
- Exécution locale désactivée par défaut ; worker Git séparé de l'application web.
- Chemins de transferts encadrés et taille des logs limitée. Masquage des valeurs de secrets connus (ne garantit pas l'absence totale de fuite).

## Limites connues

- Un éditeur peut exfiltrer indirectement un secret par une sortie ou un script sur la cible.
- Pas encore de droits par credential, isolation multi-tenant des workers, MFA/OIDC, agents à certificats ou audit HA.
- Les endpoints HTTP librement configurés peuvent joindre les réseaux accessibles depuis le conteneur : imposer un filtrage réseau sortant et des opérateurs de confiance.
- Les opérations d'alimentation des VM Proxmox sont coupées par défaut et ne remplacent pas un mécanisme de fencing PRA.
- La sauvegarde/restauration et le rollback doivent être testés avant la production.

Le gestionnaire de connexions permet la modification et le clonage côté serveur : aucune ancienne valeur secrète ne quitte le serveur. La suppression est refusée lorsqu'une tâche ou un datacenter référence le secret. La fenêtre de création depuis une tâche chiffre les secrets dans le coffre, sans les stocker en clair dans le workflow.

La configuration LDAP/AD enregistrée via l'administration est chiffrée en SQLite ; le mot de passe du bind n'est pas renvoyé au navigateur. Le test LDAP n'exécute que des opérations de lecture. Le test SMTP ne transmet aucun message et vérifie les certificats TLS ; l'authentification SMTP sans chiffrement est refusée. Les tests de connexion sont réservés aux administrateurs et doivent être limités aux hôtes approuvés par le pare-feu sortant.

La configuration LDAP/AD enregistrée via l’administration est chiffrée en SQLite. Le test LDAP réalise uniquement un bind et des recherches en lecture seule, sans retourner le mot de passe. Le test SMTP ne transmet aucun message, vérifie les certificats TLS et refuse l’authentification sans TLS. Les tests sont réservés aux administrateurs ; le pare-feu sortant doit limiter les hôtes joignables.

Les tests des connexions sont réservés aux administrateurs et audités. **Par défaut**, aucune commande distante ou envoi de message n'est effectué. Avec accord explicite, l'assistant peut envoyer un e-mail SMTP, un message Matrix ou exécuter uniquement `whoami` sur une cible SSH. Les tests ne transfèrent pas de fichier et ne modifient pas l'annuaire. Les tests d'envoi sont limités à un destinataire et espacés de 30 secondes par profil. L'acceptation SMTP ne garantit pas la livraison effective. Pour FTP en clair, aucun mot de passe n’est transmis. Les tests d’API génériques nécessitent une liste d’hôtes explicitement autorisés (`CONNECTION_TEST_ALLOWED_HOSTS`) et utilisent uniquement GET, sans suivre les redirections. Un succès HTTP ne garantit pas toujours la validité du jeton. Le filtrage réseau sortant reste indispensable.

## Mesures recommandées

VLAN d'administration dédié, listes d'autorisation réseau, aucune socket Docker montée, terminaison TLS, revue de code des workflows, identités SSH limitées, aucun compte root/admin pour les tâches courantes, branche Git protégée, mises à jour PROD auditées, rotation des secrets et audit externe immuable.

Lire le [modèle de sécurité détaillé](https://github.com/Maxime3d77/OrigamiTasks/blob/main/docs/SECURITY.md).

## Sécurité des agents et de l'annuaire

En préversion, les jetons agents sont uniques et révocables, mais restent de longue durée (pas de mTLS). Les jetons d'enrôlement sont à usage unique et expirent après 15 min. Le déploiement distant mémorise automatiquement la première clé publique SSH de chaque serveur, bloque les changements, et conserve une liste de cibles autorisées. Le mode `strict` exige une approbation manuelle. La tâche Windows tourne sous SYSTEM et l'agent Linux sous un compte non privilégié. Les scripts restent des exécutions de confiance.

Les écritures LDAP/AD sont désactivées par défaut, limitées par base DN, certificat TLS et confirmation explicite par bloc. Utiliser un compte de service à privilèges minimaux, un annuaire de test et conserver l'audit des contrôleurs de domaine.


## Déploiements groupés et connexion LDAP

Les lots d'agents nécessitent une session administrateur, une confirmation explicite et un compte SSH chiffré. Toutes les cibles doivent appartenir à `AGENT_DEPLOY_ALLOWED_HOSTS`. Une file persistante conserve un résultat par machine ; les installations interrompues ne sont pas rejouées automatiquement. Les réponses et l'audit n'exposent ni mot de passe, ni clé privée, ni sortie brute d'installation.

L'import LDAP n'accepte que des certificats **CA publics** PEM ou DER, avec accès au fichier restreint. Le contournement de la vérification du certificat TLS n'est pas proposé. Le mode « connexion manuelle » des workflows ne doit jamais stocker de mot de passe ou de jeton en clair.


### Confiance SSH à la première connexion (TOFU)

`SSH_HOST_KEY_POLICY=accept-new` ajoute automatiquement les nouvelles clés publiques d'hôte au `known_hosts` persistant d'OrigamiTasks. Toute clé différente sur un hôte déjà connu est bloquée. La toute première connexion peut néanmoins être usurpée si le réseau est compromis : pour une infrastructure sensible, utiliser `SSH_HOST_KEY_POLICY=strict` et comparer les empreintes par un canal indépendant. Les clés privées des comptes SSH restent distinctes de ces clés d'hôte.

### Dérogation exceptionnelle de vérification LDAPS/STARTTLS

Préférer importer la **CA publique émettrice** plutôt que le certificat serveur lui-même. Un fichier CRT peut être une simple feuille de certificat serveur et n'est pas une autorité CA. Pour un dépannage exceptionnel, l'administrateur hôte peut activer ALLOW_INSECURE_LDAP_TLS=true dans le .env et redémarrer le conteneur, puis cocher et enregistrer « Ignorer la vérification du certificat LDAP » dans Administration → LDAP. **Avertissement :** la connexion reste chiffrée, mais le serveur n'est plus authentifié : des identifiants LDAP peuvent être interceptés par un adversaire réseau. Cette dérogation concerne aussi l'authentification LDAP, les tests et les actions LDAP des workflows. La retirer rapidement après dépannage.


### Permissions des workflows
Les administrateurs disposent de tous les droits. Les opérateurs et lecteurs nécessitent une autorisation explicite par groupe ou identifiant utilisateur. Lecture, exécution, modification des métadonnées, journaux et annulation sont configurables ; modification implique exécution, et toute autorisation rend le workflow visible. Les anciennes ACL conservent leurs droits implicites sur les journaux et l’annulation jusqu’à l’enregistrement de permissions explicites. Étapes exécutables, planification, activation, coffre et ACL sont réservés aux administrateurs. Les autorisations du portail restent indépendantes.
