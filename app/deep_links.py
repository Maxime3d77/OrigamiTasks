"""Runtime console links; no private deployment URL is stored in source."""
import re
from . import agent_settings


def console_origin(value=None):
    raw = value or agent_settings.current()['controller_url']
    if not isinstance(raw, str) or not re.fullmatch(
            r'https://(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::[0-9]+)?/?', raw.strip()):
        raise ValueError('Renseigner une URL HTTPS de console valide dans la tâche Matrix ou les paramètres de connexion des agents')
    return agent_settings.validate_origin(raw)


def resource_url(kind, resource_id, origin=None):
    if kind not in ('runs', 'jobs') or not isinstance(resource_id, int) or isinstance(resource_id, bool) or resource_id < 1:
        raise ValueError('Identifiant de workflow ou d’exécution indisponible')
    return console_origin(origin) + '/#/' + kind + '/' + str(resource_id)


def preview_message(message):
    if not isinstance(message, str):
        return message
    # Fictional URLs only: preview never reads or sends a real run link.
    targets = {'run.url':'https://tasks.example.org/#/runs/123',
               'job.url':'https://tasks.example.org/#/jobs/42',
               'workflow.url':'https://tasks.example.org/#/jobs/42',
               'run.duration':'03 min 24 s','run.duration_seconds':'204',
               'job.name':'Déploiement de certificats','workflow.name':'Déploiement de certificats'}
    return re.sub(r'\{\{\s*(run\.url|job\.url|workflow\.url|run\.duration_seconds|run\.duration|job\.name|workflow\.name)\s*\}\}',
                  lambda match: targets[match.group(1)], message)
