# Agents Linux et Windows pour les workflows

OrigamiTasks utilise un agent HTTPS sortant par hôte pour exécuter les tâches,
remonter leurs résultats et fournir les métriques du processus agent.
Avant le déploiement, configurer dans **Agents Linux / Windows** l'URL HTTPS
joignable de la console. L'hôte doit vérifier le certificat TLS et l'identité
de la console.

## Rôles

Le module **Standard** est toujours actif. Il exécute les actions autorisées
et remonte état, version, CPU et RAM. Sous Linux, le module **Proxmox**
optionnel identifie les hôtes utilisés pour l'inventaire et les actions
d'administration. Sous Windows, seul Standard est proposé pour PowerShell,
processus, services et tâches métier.

Il n'existe plus de superviseur autonome de réplication ou de service
de reprise séparé. Le rôle Proxmox n'autorise aucune opération de VM sans
une demande explicite dans un workflow.

## Déploiement et mises à jour

L'administrateur déploie les agents via SSH et une identité du coffre.
Le déploiement groupé depuis un cluster Proxmox découvre les nœuds, gère
le groupe SSH et vérifie les hôtes sélectionnés, sans configuration de
sites de secours.

Les mises à jour préservent l'identité et l'enrôlement. Sous Linux, la
version 0.3.45 arrête et désactive l'ancien service spécifique PRA après
vérification du service d'agent Standard. Elle supprime les anciens
scripts auxiliaires mais ne touche pas aux VM, disques LVM ou journaux
historiques Proxmox.

La désinstallation d'un agent reste une action administrateur explicite
avec vérification de l'hôte et de l'identité.
