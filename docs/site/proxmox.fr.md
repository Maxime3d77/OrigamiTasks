# Intégration Proxmox VE pour les tâches

OrigamiTasks se connecte à Proxmox VE à l'aide d'identifiants API enregistrés
dans le coffre chiffré. Depuis **DC Proxmox**, déclarer les clusters et serveurs
autonomes, renseigner l'URL HTTPS, la validation TLS et le jeton autorisé.
La découverte des ressources ne modifie aucun stockage.

## Découverte des ressources

Le bouton **Découvrir les nœuds/VM** inventorie les nœuds, machines QEMU,
conteneurs LXC et stockages. La recherche par nom, VMID ou hôte, les filtres
par type, le tri et la pagination restent disponibles. La consultation est
en lecture seule : aucune VM ne démarre à cette étape.

## Actions des workflows

L'adaptateur de tâches `proxmox` permet l'inventaire et, avec autorisation
administrateur explicite, le démarrage, l'arrêt et le redémarrage de VM.
Il contrôle l'identité de la cible et les droits du compte API. Le rôle
facultatif **Proxmox** d'un agent Linux sert à l'inventaire et au déploiement
encadré des agents sur les nœuds. Ce n'est pas un moteur de réplication.

## Périmètre du logiciel

OrigamiTasks n'administre plus de VM protégées, de copie automatique entre
clusters, de simulation de bascule ni de moteur de reprise. Les anciennes VM
et les volumes LVM créés précédemment ne sont pas supprimés par la mise à jour.

Pour éviter un démarrage accidentel, l'adaptateur de workflow refuse toujours
de démarrer une ancienne VM de secours explicitement inscrite dans la base
historique. Les autres actions Proxmox classiques sont conservées.
