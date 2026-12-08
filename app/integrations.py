"""Managed integrations. No shell fallback for API actions; all secrets come from vault.

V0.2 deliberately does not implement cross-cluster VM replication or remote migration:
those require dedicated replication agents, storage-aware validation and fencing.
"""
import json
import ipaddress
import re
import shlex
from urllib.parse import quote, urlsplit
import httpx
from . import config, db, proxmox_cas, matrix_format


class IntegrationError(Exception):
    pass


def authorized_origin(raw_url, allowed_hosts, *, admin_proxmox=False, admin_matrix=False):
    """Validate an HTTPS API origin; never follow redirects with tokens.

    For Proxmox and Matrix, an administrator-created connection in the
    encrypted vault authorizes *only its saved HTTPS origin*. A workflow
    cannot redirect a bot token to a manually supplied different endpoint.
    Generic API connections still require their explicit allow-list.
    """
    url = str(raw_url or '').strip().rstrip('/')
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except (ValueError, TypeError):
        raise IntegrationError("Port de l'URL Proxmox invalide") from None
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or
            parsed.password or parsed.query or parsed.fragment or
            parsed.path not in ('', '/')):
        raise IntegrationError('URL HTTPS racine obligatoire (sans identifiants ni chemin)')
    host = parsed.hostname.lower().rstrip('.')
    if admin_proxmox or admin_matrix:
        # This origin is saved in an administrator-controlled vault connection,
        # not generated from arbitrary workflow parameters. No .env allowlist.
        # Restrict ports per connector; never allow a local or metadata host.
        approved_ports = (None, 443, 8006) if admin_proxmox else (None, 443, 8443, 8448)
        if (port not in approved_ports or host == 'localhost' or
                host.endswith('.localhost') or host in ('metadata.google.internal',)):
            raise IntegrationError('Hôte HTTPS ou port interdit pour ce connecteur')
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast:
                raise IntegrationError('Adresse locale ou spéciale interdite')
        return url
    if not allowed_hosts:
        raise IntegrationError("Connecteur désactivé : configurer la liste des hôtes autorisés dans .env")
    allowed = {item.strip().lower() for item in allowed_hosts.split(',') if item.strip()}
    effective = (host+':'+str(port)) if port else host
    if host not in allowed and effective not in allowed:
        raise IntegrationError(
            'Hôte Proxmox absent de PROXMOX_ALLOWED_HOSTS (FQDN ou FQDN:8006 à ajouter)'
        )
    return url


def matrix_origin(raw_url):
    """Validate an admin-saved Matrix vault homeserver, without .env settings.

    Only an admin can create/edit this profile. Use the same origin for
    whoami, room membership and message delivery (no redirects).
    """
    base = authorized_origin(raw_url, '', admin_matrix=True)
    parsed = urlsplit(base)
    host = parsed.hostname.lower().rstrip('.')
    # Normalize case, trailing DNS dot and default port so matching is exact.
    authority = ('[' + host + ']') if ':' in host else host
    if parsed.port not in (None, 443):
        authority += ':' + str(parsed.port)
    return 'https://' + authority


def matrix_message(opts, cred, run_id, step_id, timeout):
    # Credentials may be used only with the homeserver authorized in their
    # administrator-managed Matrix vault profile. Never use an arbitrary
    # manual workflow endpoint with the bot token.
    if not isinstance(cred, dict) or not cred.get('homeserver'):
        raise IntegrationError('Sélectionner une connexion Matrix enregistrée dans le coffre')
    base = matrix_origin(cred['homeserver'])
    requested = opts.get('homeserver')
    if requested and matrix_origin(requested) != base:
        raise IntegrationError('Homeserver différent de celui de la connexion Matrix du coffre')
    room_id = str(opts.get('room_id') or '')
    body = str(opts.get('message') or '')
    token = cred.get('token') or ''
    if not (room_id.startswith('!') or room_id.startswith('#')) or len(room_id) > 255:
        raise IntegrationError('Room ID Matrix invalide')
    try:
        content = matrix_format.message_content(body, opts.get('message_format', 'plain'))
    except matrix_format.MessageFormatError as exc:
        raise IntegrationError(str(exc)) from None
    if not token:
        raise IntegrationError('Un token Matrix du coffre est nécessaire')
    # Deterministic transaction id enables idempotent delivery on retries.
    txn = re.sub(r'[^a-zA-Z0-9_.-]','-',f'origami-{run_id}-{step_id}')[:100]
    headers = {'Authorization': 'Bearer '+token}
    def check(response, action):
        if 200 <= response.status_code < 300:
            return
        try:
            code = str(response.json().get('errcode', ''))
        except (ValueError, AttributeError):
            code = ''
        # Do not log arbitrary remote text, URLs, credentials or message contents.
        code = code if re.fullmatch(r'M_[A-Z_]{1,60}', code) else ''
        hint = {401:'token invalide ou expiré',403:'accès au salon refusé',
                404:'salon ou endpoint introuvable',429:'limite de débit atteinte'}.get(response.status_code,'vérifier le serveur Matrix')
        raise IntegrationError(f'{action} : HTTP {response.status_code} {code} ({hint})'.replace('  ', ' '))
    with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
        if room_id.startswith('#'):
            response = client.get(base+'/_matrix/client/v3/directory/room/'+quote(room_id,safe=''), headers=headers)
            check(response, 'Résolution du salon')
            room_id = str(response.json().get('room_id', ''))
            if not room_id.startswith('!') or len(room_id)>255:
                raise IntegrationError('Identifiant du salon absent ou invalide')
        path='/_matrix/client/v3/rooms/'+quote(room_id,safe='')+'/send/m.room.message/'+txn
        response=client.put(base+path,headers=headers,json=content)
        check(response, 'Envoi du message')
    result=response.json()
    return 'Matrix : événement envoyé '+str(result.get('event_id',''))[:200]


def ansible_paths(opts):
    """Build a quoted ansible-playbook invocation on the SSH runner.

    Without a workdir, preserve the original managed directory layout.
    With an explicit workdir, use the existing remote repository and inventory.
    All paths are remote, not local to the controller.
    """
    workdir = str(opts.get('workdir') or '').strip()
    playbook = str(opts.get('playbook') or '')
    inventory = str(opts.get('inventory') or '')
    binary = str(opts.get('ansible_binary') or 'ansible-playbook').strip()

    def path_ok(value, *, absolute=False, yaml=False):
        if not value or len(value) > 1024 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            return False
        if absolute and not value.startswith('/'):
            return False
        if value.startswith('-') or '..' in value.split('/'):
            return False
        return not yaml or value.lower().endswith(('.yml', '.yaml'))

    if workdir:
        if not path_ok(workdir, absolute=True):
            raise IntegrationError('Répertoire de travail Ansible absolu invalide')
        if not path_ok(playbook, yaml=True):
            raise IntegrationError('Chemin du playbook Ansible invalide')
        if not path_ok(inventory):
            raise IntegrationError('Chemin de l’inventaire Ansible invalide')
        # Prefix relative paths so neither can be interpreted as a CLI option.
        playbook = playbook if playbook.startswith('/') else './'+playbook
        inventory = inventory if inventory.startswith('/') else './'+inventory
    else:
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_./-]{0,180}\.ya?ml',playbook) or '..' in playbook.split('/'):
            raise IntegrationError('Playbook relatif invalide ; renseigner un répertoire de travail pour les chemins personnalisés')
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_./-]{0,180}',inventory) or '..' in inventory.split('/'):
            raise IntegrationError('Inventaire relatif invalide ; renseigner un répertoire de travail pour les chemins personnalisés')
        root = '/opt/origamitasks/ansible'
        playbook, inventory = f'{root}/playbooks/{playbook}', f'{root}/inventories/{inventory}'

    if binary != 'ansible-playbook' and (
            not path_ok(binary, absolute=True) or binary.rsplit('/',1)[-1] != 'ansible-playbook'):
        raise IntegrationError('Exécutable Ansible : chemin absolu vers ansible-playbook attendu')
    return workdir, playbook, inventory, binary


def ansible_command(opts):
    workdir, playbook, inventory, binary = ansible_paths(opts)
    env=['env','ANSIBLE_FORCE_COLOR=0','ANSIBLE_NOCOLOR=1'] if opts.get('_plain_list') is True else (['env','PYTHONUNBUFFERED=1','ANSIBLE_FORCE_COLOR=1','ANSIBLE_NOCOLOR=0'] if opts.get('_unbuffered') is True else [])
    cmd=env+[binary,'-i',inventory,playbook]
    if opts.get('limit'):
        limit=str(opts['limit']).strip()
        if not limit or len(limit)>150 or any(c in limit for c in '\r\n\x00') or limit.startswith('-'):
            raise IntegrationError('Limite Ansible invalide : saisir les hôtes/groupes sans -l')
        cmd += ['--limit',limit]
    modes = [flag for key, flag in (('check','--check'),('syntax_check','--syntax-check'),('list_hosts','--list-hosts')) if opts.get(key) is True]
    if len(modes)>1:
        raise IntegrationError('Sélectionner un seul mode Ansible : simulation, syntaxe ou liste des hôtes')
    cmd.extend(modes)
    variables=opts.get('extra_vars') or '{}'
    if isinstance(variables,str):
        try: variables=json.loads(variables)
        except (ValueError,TypeError) as ex: raise IntegrationError('extra_vars doit être un objet JSON') from ex
    if not isinstance(variables,dict) or len(json.dumps(variables)) > 10000:
        raise IntegrationError('extra_vars JSON invalide')
    if variables:
        cmd += ['--extra-vars', json.dumps(variables,separators=(',',':'),ensure_ascii=True)]
    command = ' '.join(shlex.quote(x) for x in cmd)
    if workdir:
        command = 'cd -- '+shlex.quote(workdir)+' && '+command
    if opts.get('load_profile') is True:
        command = 'bash -c '+shlex.quote('set -e; if [ -f "$HOME/.profile" ]; then . "$HOME/.profile"; fi; '+command)
    return command

# Extract only inventory aliases on the remote runner. Host variables (which
# may contain secrets) never cross the SSH channel as inventory JSON.
INVENTORY_HOSTS_SCRIPT = """
import json, re, sys
data = json.load(sys.stdin)
groups = set(data) - {'_meta'}
hosts = set(data.get('_meta', {}).get('hostvars', {}))
for name in groups:
    hosts.update(data[name].get('hosts', []))
safe = sorted(h for h in hosts if isinstance(h, str)
              and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,149}', h)
              and '..' not in h and h not in groups
              and h.lower() not in ('all', 'ungrouped', 'localhost'))
print('ORIGAMI_INVENTORY_HOSTS=' + json.dumps(safe, ensure_ascii=True))
"""


def validate_single_playbook_host(output,target):
    """Check all plays reported by ansible-playbook --list-hosts."""
    lines=output.splitlines()
    plays=sum(bool(re.match(r'^\s*play #\d+\b',line)) for line in lines)
    sections=0
    hosts=set()
    for i,line in enumerate(lines):
        match=re.fullmatch(r'\s*hosts \((\d+)\):\s*',line)
        if not match:
            continue
        sections+=1
        count=int(match.group(1))
        if count>1 or i+count>=len(lines):
            raise IntegrationError('La cible sélectionne plusieurs hôtes ou la réponse est incomplète')
        for host in lines[i+1:i+1+count]:
            if not host.startswith((' ','\t')) or host.strip()!=target:
                raise IntegrationError('La cible ne correspond pas au nom individuel demandé')
            hosts.add(host.strip())
    if not plays or sections!=plays or hosts!={target}:
        raise IntegrationError('Aucun hôte individuel correspondant dans les plays du playbook')


def ansible_inventory_command(opts):
    workdir, _, inventory, binary = ansible_paths(opts)
    if any('{{' in str(opts.get(k,'')) for k in ('workdir','playbook','inventory','ansible_binary','extra_vars')):
        raise IntegrationError('Découverte : les chemins et variables Ansible doivent être fixes')
    binary = binary.rsplit('/',1)[0]+'/ansible-inventory' if '/' in binary else 'ansible-inventory'
    args = ['env','ANSIBLE_NOCOLOR=1','ANSIBLE_FORCE_COLOR=0',binary,'-i',inventory,'--list']
    variables = opts.get('extra_vars') or {}
    if isinstance(variables,str):
        try: variables=json.loads(variables)
        except (ValueError,TypeError) as exc: raise IntegrationError('Variables Ansible JSON invalides') from exc
    if not isinstance(variables,dict) or len(json.dumps(variables))>10000:
        raise IntegrationError('Variables Ansible JSON invalides')
    if variables:
        args += ['--extra-vars',json.dumps(variables,separators=(',',':'),ensure_ascii=True)]
    command=' '.join(shlex.quote(x) for x in args)+' | python3 -c '+shlex.quote(INVENTORY_HOSTS_SCRIPT)
    if workdir: command='cd -- '+shlex.quote(workdir)+' && '+command
    if opts.get('load_profile') is True:
        command='if [ -f "$HOME/.profile" ]; then . "$HOME/.profile" || exit $?; fi; '+command
    return 'bash -o pipefail -c '+shlex.quote(command)


def proxmox_request(origin, cred, path, timeout=20, method='GET', data=None):
    base=authorized_origin(origin,config.PROXMOX_ALLOWED_HOSTS,admin_proxmox=True)
    ident=str(cred.get('username') or '')
    token=str(cred.get('token') or '')
    if not re.fullmatch(r'[a-zA-Z0-9_.-]+@[a-zA-Z0-9_.-]+![a-zA-Z0-9_.-]+', ident) or not token:
        raise IntegrationError('Coffre Proxmox : username=user@realm!tokenname et token=SECRET')
    if not path.startswith('/api2/json/') or '://' in path or '\\' in path:
        raise IntegrationError('Chemin Proxmox invalide')
    # A CA chosen in the web UI takes priority over the legacy env fallback.
    tls_verify=False if cred.get('skip_tls_verification') is True else proxmox_cas.verify_value(cred.get('ca_cert'))
    with httpx.Client(timeout=timeout,follow_redirects=False,trust_env=False,verify=tls_verify) as client:
        response=client.request(method,base+path,headers={'Authorization':f'PVEAPIToken={ident}={token}'},data=data)
    response.raise_for_status()
    result=response.json()
    if not isinstance(result,dict) or 'data' not in result:
        raise IntegrationError('Réponse Proxmox inattendue')
    return result['data']


def discover_datacenter(dc, cred, timeout=20):
    cred=dict(cred,ca_cert=dc.get('ca_cert') or cred.get('ca_cert') or '',
              skip_tls_verification=bool(dc.get('skip_tls_verification', False)))
    resources=proxmox_request(dc['url'],cred,'/api2/json/cluster/resources',timeout)
    if not isinstance(resources,list):
        raise IntegrationError('Inventaire Proxmox indisponible')
    result=[]
    for item in resources:
        if not isinstance(item,dict) or item.get('type') not in ('node','qemu','lxc','storage'):
            continue
        # Intentionally expose a restricted view of Proxmox properties.
        result.append({k:item.get(k) for k in ('id','type','node','vmid','name','status','maxmem','mem','maxdisk','disk','storage','cpu','maxcpu') if k in item})
    return result[:10000]


def configured_datacenter(dc_id):
    try: id_=int(dc_id)
    except (ValueError,TypeError): raise IntegrationError('Datacenter ID invalide')
    with db.session() as con:
        item=con.execute('SELECT id,name,url,credential_id,kind,ca_cert,skip_tls_verification FROM datacenters WHERE id=?',(id_,)).fetchone()
    if not item: raise IntegrationError('Datacenter introuvable')
    return dict(item)


def proxmox_task(opts, load_credential, timeout):
    dc=configured_datacenter(opts.get('datacenter_id'))
    cred=load_credential(dc['credential_id'])
    cred=dict(cred,ca_cert=dc.get('ca_cert') or cred.get('ca_cert') or '',
              skip_tls_verification=bool(dc.get('skip_tls_verification', False)))
    action=opts.get('action','inventory')
    if action=='inventory':
        resources=discover_datacenter(dc,cred,timeout)
        counts={kind:sum(r.get('type')==kind for r in resources) for kind in ('node','qemu','lxc','storage')}
        return json.dumps({'datacenter':dc['name'],'count':counts,'resources':resources[:100]},ensure_ascii=False)
    if action not in ('start','shutdown','reboot'):
        raise IntegrationError('Action Proxmox non autorisée (réplication/migration non implémentées)')
    if not config.ALLOW_PROXMOX_ACTIONS or not opts.get('approved'):
        raise IntegrationError('Actions Proxmox désactivées : ALLOW_PROXMOX_ACTIONS=true et validation explicite requises')
    node=str(opts.get('node',''))
    try:vmid=int(opts.get('vmid'))
    except (TypeError,ValueError):raise IntegrationError('VMID invalide')
    if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,100}',node) or not 100 <= vmid <= 999999999:
        raise IntegrationError('Nœud ou VMID invalide')
    # Retired PRA replicas may still exist in a historical database. Never
    # silently start an old standby VM from a workflow on upgrade.
    if action in ('start', 'reboot'):
        with db.session() as con:
            historical = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='dr_protected_vms'"
            ).fetchone()
            if historical:
                standby = con.execute(
                    "SELECT 1 FROM dr_protected_vms WHERE target_dc_id=? AND target_vmid=?",
                    (dc["id"], vmid)
                ).fetchone()
                if standby:
                    raise IntegrationError("Ancienne VM de secours : démarrage volontaire bloqué pour sécurité")
    # Fail closed: confirm target is the expected QEMU VM before a power action.
    resources=discover_datacenter(dc,cred,timeout)
    if not any(r.get('type')=='qemu' and r.get('vmid')==vmid and r.get('node')==node for r in resources):
        raise IntegrationError('VM non trouvée sur ce nœud : action annulée')
    path=f'/api2/json/nodes/{quote(node)}/qemu/{vmid}/status/{action}'
    upid=proxmox_request(dc['url'],cred,path,timeout,method='POST')
    return json.dumps({'datacenter':dc['name'],'vmid':vmid,'action':action,'upid':upid},ensure_ascii=False)


