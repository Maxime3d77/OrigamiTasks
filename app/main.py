"""OrigamiTasks — single-node Linux control plane / API / scheduler."""
import json
import re
import secrets
import ssl
import hmac
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import selfservice, run_history, local_accounts, sso
from . import config, db, engine, scheduler, dependencies, security, integrations, agents, connections, ldap_settings, connection_tests, ssh_inventory, agent_deployments, host_keys, proxmox_cas, agent_uninstall, agent_modules, proxmox_fleet, agent_settings, agent_updates


@asynccontextmanager
async def lifespan(app):
    if not config.VAULT_KEY:
        raise RuntimeError('VAULT_KEY manquant — utiliser ops/bootstrap.sh')
    security.cipher()  # validation before accepting requests
    db.initialize()
    security.initialize_admin()
    engine.start()
    scheduler.start()
    agent_deployments.start()
    agent_updates.start()
    backups.start()
    backup_sftp.start()
    backup_alerts.start()
    yield
    scheduler.STOP.set()
    engine.STOP.set()
    agent_deployments.STOP.set()
    agent_updates.STOP.set()
    backups.STOP.set()
    backup_sftp.STOP.set()
    backup_alerts.STOP.set()


app = FastAPI(title='OrigamiTasks', version=config.APP_VERSION, docs_url=None, redoc_url=None, lifespan=lifespan)
STATIC = Path(__file__).resolve().parent.parent / 'static'
app.mount('/assets', StaticFiles(directory=STATIC), name='assets')


from . import maintenance


@app.middleware('http')
async def browser_security(request, call_next):
    if maintenance.restoring() and request.url.path.startswith('/api') and request.url.path!='/api/health':
        return JSONResponse({'detail':'Restauration en cours : opérations suspendues'},status_code=503,headers={'Retry-After':'15','Cache-Control':'no-store'})
    limit=256*1024*1024 if request.url.path=='/api/admin/backups/import' and request.method=='POST' else 2_000_000
    if request.headers.get('content-length') and int(request.headers['content-length']) > limit:
        return JSONResponse({'detail':'Corps de requête trop volumineux'},status_code=413)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Cache-Control'] = 'no-store' if request.url.path.startswith('/api') else 'private, max-age=0'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    return response


@app.get('/')
def frontend():
    # Always serve the effective backend version in the UI and asset URLs.
    # Keep app version in config.APP_VERSION as the single source of truth.
    template=(STATIC / 'index.html').read_text(encoding='utf-8')
    try: enabled=sso.current()[0]['enabled']
    except Exception: enabled=False  # standard access remains available
    return HTMLResponse(template.replace('__APP_VERSION__', config.APP_VERSION).replace('__SSO_HIDDEN__','' if enabled else 'hidden').replace('__STANDARD_HIDDEN__','hidden' if enabled else ''))


@app.get('/api/health')
def health():
    return {'status':'ok','name':'OrigamiTasks','version':config.APP_VERSION}


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=1000)


FAILED_LOGINS = {}


@app.post('/api/login')
def login(payload: Login, request: Request, response: Response):
    import time
    ip = request.client.host if request.client else 'unknown'
    times = [x for x in FAILED_LOGINS.get(ip,[]) if time.monotonic()-x < 600]
    if len(times) >= 7:
        raise HTTPException(429, 'Trop de tentatives. Réessayez dans 10 minutes')
    user = security.authenticate(payload.username,payload.password)
    if not user:
        times.append(time.monotonic())
        FAILED_LOGINS[ip] = times
        db.audit(payload.username,'auth.failed','login')
        raise HTTPException(401,'Identifiants incorrects ou groupe non autorisé')
    FAILED_LOGINS.pop(ip,None)
    sid,csrf = security.create_session(user)
    response.set_cookie('origami_session',sid,max_age=config.SESSION_HOURS*3600,httponly=True,
                        secure=config.COOKIE_SECURE,samesite='strict',path='/')
    response.set_cookie('origami_csrf',csrf,max_age=config.SESSION_HOURS*3600,httponly=False,
                        secure=config.COOKIE_SECURE,samesite='strict',path='/')
    db.audit(user['username'],'auth.login','login')
    return {'user':security.present_user(user)}


@app.get('/api/admin/sso')
def get_sso(request:Request):
    security.require(request,role='admin')
    return sso.public()


@app.put('/api/admin/sso')
def put_sso(payload:dict[str,Any],request:Request):
    actor=security.require(request,role='admin',mutate=True)
    try: sso.save(payload,actor['username'])
    except sso.SSOError as exc: raise HTTPException(422,str(exc)) from None
    return sso.public()


@app.post('/api/admin/sso/test')
def test_sso(request:Request):
    security.require(request,role='admin',mutate=True)
    try:
        cfg,_=sso.current()
        if not cfg['issuer']: raise sso.SSOError('Issuer manquant')
        with sso.http_client() as client: sso.discover(cfg,client)
    except Exception as exc: raise HTTPException(422,sso.report('Découverte OIDC',exc)) from None
    return {'ok':True}


def sso_failure():
    response=RedirectResponse('/?sso_error=1',status_code=303)
    response.delete_cookie('origami_sso_flow',path='/api/auth/sso',secure=True,httponly=True,samesite='lax')
    return response


@app.get('/api/auth/sso/start')
def sso_start(next:str=''):
    try:
        url,browser=sso.begin(next)
        response=RedirectResponse(url,status_code=303)
        response.set_cookie('origami_sso_flow',browser,max_age=300,secure=True,httponly=True,samesite='lax',path='/api/auth/sso')
        return response
    except Exception as exc:
        db.audit('sso','auth.failed','login',sso.report('Démarrage',exc))
        return sso_failure()


@app.get('/api/auth/sso/callback')
def sso_callback(request:Request,code:str='',state:str='',error:str=''):
    try:
        browser=request.cookies.get('origami_sso_flow','')
        if error:
            sso.consume(state,browser)
            db.audit('sso','auth.failed','login',sso.report('Retour fournisseur',sso.SSOError('Authentification refusée ou annulée')))
            return sso_failure()
        user,revision,next_route=sso.finish(code,state,browser)
        sid,csrf=security.create_session(user,auth_method='sso',sso_revision=revision)
        response=RedirectResponse('/'+next_route,status_code=303)
        response.set_cookie('origami_session',sid,max_age=config.SESSION_HOURS*3600,httponly=True,secure=True,samesite='strict',path='/')
        response.set_cookie('origami_csrf',csrf,max_age=config.SESSION_HOURS*3600,httponly=False,secure=True,samesite='strict',path='/')
        response.delete_cookie('origami_sso_flow',path='/api/auth/sso',secure=True,httponly=True,samesite='lax')
        db.audit(user['username'],'auth.login','login','SSO')
        return response
    except Exception as exc:
        db.audit('sso','auth.failed','login',sso.report('Callback',exc))
        return sso_failure()


@app.get('/api/me')
def me(request: Request):
    return {'user':security.present_user(security.require(request))}


@app.post('/api/logout')
def logout(request: Request, response: Response):
    user = security.require(request,mutate=True)
    sid = request.cookies.get('origami_session','')
    with db.session() as con:
        con.execute('DELETE FROM sessions WHERE sid_hash=?',(security.sha(sid),))
    response.delete_cookie('origami_session',path='/')
    response.delete_cookie('origami_csrf',path='/')
    db.audit(user['username'],'auth.logout','logout')
    return {'ok':True}



# Administration endpoints require session + CSRF; agent endpoints are bearer-only.
@app.get('/api/admin/agent-settings')
def read_agent_settings(request:Request):
    security.require(request,role='admin')
    return agent_settings.current()


@app.put('/api/admin/agent-settings')
def save_agent_settings(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    value=agent_settings.update(payload)
    db.audit(user['username'],'agents.controller-url.update','agents',
             'URL HTTPS de contact des agents modifiée')
    return value


@app.get('/api/agents')
def list_agents(request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        rows=con.execute('SELECT id,name,platform,group_name,hostname,version,enrolled,revoked,last_seen,cpu_percent,memory_mb,uninstalled_at,installed_controller_url,modules_json,modules_revision,modules_applied_revision,modules_reported_json,created_at FROM agents ORDER BY id DESC').fetchall()
    cutoff=agents.utc_plus(-90)
    return {'items':[agent_modules.describe(dict(r,status=('uninstalled' if r['uninstalled_at'] else 'revoked' if r['revoked'] else 'pending' if not r['enrolled'] else
        'online' if r['last_seen'] and r['last_seen']>=cutoff else 'offline'))) for r in rows]}


@app.put('/api/agents/{agent_id}/modules')
def configure_agent_modules(agent_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    result=agent_modules.set_modules(agent_id,payload)
    db.audit(user['username'],'agent.modules.configure',agent_id,
             'revision='+str(result['revision'])+' roles='+','.join(
                 k for k,v in result['modules'].items() if v))
    return result


@app.post('/api/agents/enrollments')
def create_agent_enrollment(payload:dict[str,Any], request:Request):
    user=security.require(request,role='admin',mutate=True)
    result=agents.register(str(payload.get('name') or ''),str(payload.get('platform') or ''),
                           str(payload.get('group') or 'default'))
    db.audit(user['username'],'agent.registration',result['id'])
    return result  # token visible exactly once


@app.post('/api/agents/deploy')
def deploy_agent(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    if payload.get('credential_id'):
        with db.session() as con:
            credential_kind=con.execute("SELECT kind FROM credentials WHERE id=?",
                (payload['credential_id'],)).fetchone()
        if not credential_kind or credential_kind['kind']!='ssh':
            raise HTTPException(422,'Une identité SSH du coffre est obligatoire')
    try:
        result=agents.deploy(payload)
    except HTTPException:
        raise
    except Exception as exc:
        # Do not leak paths, SSH passwords or remote command output to browsers.
        raise HTTPException(502,'Installation distante échouée : '+type(exc).__name__)
    db.audit(user['username'],'agent.deploy',result['id'],result['name'])
    return result



@app.post('/api/agents/deploy/batch')
def batch_deploy_agents(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        result=agent_deployments.queue(payload,user['username'])
    except (agent_deployments.DeploymentError,ssh_inventory.InventoryError) as exc:
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'agent.deploy.batch',result['batch_id'],
             str(result['total'])+' serveur(s)')
    return result


@app.get('/api/agents/deploy/batches')
def agent_deploy_batch_status(request:Request):
    security.require(request,role='admin')
    return agent_deployments.list_batches()


@app.post('/api/agents/deploy/batches/cleanup')
def agent_deploy_batch_cleanup(request:Request):
    user=security.require(request,role='admin',mutate=True)
    result=agent_deployments.cleanup_completed(keep=20,older_than_days=30)
    db.audit(user['username'],'agent.deploy.batch.cleanup','history',
             str(result['removed'])+' lots terminés purgés')
    return result


@app.get('/api/agents/updates')
def list_agent_updates(request:Request):
    security.require(request,role='admin')
    return agent_updates.jobs()


@app.post('/api/agents/updates')
def queue_agent_updates(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    if not isinstance(payload,dict) or set(payload)!={'agent_ids','credential_id','approved'}:
        raise HTTPException(422,'Sélection, identité SSH et confirmation obligatoires')
    try:
        return agent_updates.queue(payload['agent_ids'],payload['credential_id'],
                                   payload['approved'],user['username'])
    except agent_updates.UpdateError as exc:
        raise HTTPException(422,str(exc)) from None


@app.post('/api/agents/{agent_id}/revoke')
def revoke_agent(agent_id:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    agents.revoke(agent_id)
    db.audit(user['username'],'agent.revoke',agent_id)
    return {'ok':True}


@app.post('/api/agents/{agent_id}/uninstall')
def uninstall_agent(agent_id:int,request:Request,payload:dict[str,Any]):
    user=security.require(request,role='admin',mutate=True)
    # Preserve an audit trail even when SSH or the host identity check fails.
    db.audit(user['username'],'agent.uninstall.attempt',agent_id,'SSH host removal requested')
    try:
        result=agent_uninstall.uninstall(agent_id,payload)
    except agent_uninstall.AgentUninstallError as exc:
        db.audit(user['username'],'agent.uninstall.failed',agent_id,type(exc).__name__)
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'agent.uninstall.success',agent_id,'Retiré par SSH et jeton révoqué')
    return result


@app.post('/api/agent/enroll')
def agent_enroll(payload:dict[str,Any]):
    return agents.enroll(payload)


@app.post('/api/agent/poll')
def agent_poll(payload:dict[str,Any],request:Request):
    return agents.poll(agents.authenticate(request),payload)


@app.post('/api/agent/report')
def agent_report(payload:dict[str,Any],request:Request):
    return agents.report(agents.authenticate(request),payload)


from . import data_tasks, matrix_format, deep_links


@app.post('/api/matrix/preview')
def matrix_preview(payload:dict[str,Any], request:Request):
    security.require(request, role='operator', mutate=True)
    try:
        return matrix_format.message_content(deep_links.preview_message(payload.get('message','')), payload.get('message_format','markdown'))
    except matrix_format.MessageFormatError as exc:
        raise HTTPException(422, str(exc)) from None

VALID_TYPES = {'shell','powershell','ssh','sftp','ftp','email','http','delay','set_variable','matrix','ansible','proxmox','file','agent','directory','data'}


def validate_job(payload):
    name = str(payload.get('name','')).strip()
    if not 1 <= len(name) <= 120:
        raise HTTPException(422,'Nom obligatoire (120 caractères maximum)')
    steps = payload.get('steps_json',[])
    if not isinstance(steps,list) or len(steps)>80:
        raise HTTPException(422,'Étapes invalides (80 maximum)')
    ids = set()
    for step in steps:
        if not isinstance(step,dict):
            raise HTTPException(422,'Étape invalide')
        sid = str(step.get('id',''))
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,60}',sid) or sid in ids:
            raise HTTPException(422,'ID d’étape invalide ou dupliqué')
        ids.add(sid)
        if step.get('type') not in VALID_TYPES:
            raise HTTPException(422,'Type d’étape inconnu')
        if not isinstance(step.get('config'),dict) or len(json.dumps(step['config']))>50_000:
            raise HTTPException(422,'Configuration d’étape invalide')
        if step.get('type') == 'matrix' and step['config'].get('message_format') not in (None, '', 'plain', 'markdown'):
            raise HTTPException(422,'Format de message Matrix inconnu')
        if step.get('type') == 'matrix' and step['config'].get('console_url'):
            try:
                step['config']['console_url'] = deep_links.console_origin(step['config']['console_url'])
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
        if step.get('type') == 'data':
            try:
                data_tasks.validate_config(step['config'])
            except data_tasks.DataTaskError as exc:
                raise HTTPException(422,str(exc)) from None
        connection_mode=step['config'].get('connection_mode')
        if connection_mode is not None:
            if connection_mode not in ('manual','vault'):
                raise HTTPException(422,'Mode de connexion invalide')
            typ=step.get('type')
            kind={'email':'smtp','http':'api','ssh':'ssh','sftp':'ssh',
                  'ansible':'ssh','ftp':'ftp','matrix':'matrix','directory':'ldap'}.get(typ)
            if not kind:
                raise HTTPException(422,'Mode coffre/manuel non applicable à cette tâche')
            cid=step['config'].get('credential_id')
            need_cred=(connection_mode=='vault' and typ not in ('directory',)) or (
                typ in ('ssh','sftp','ansible','matrix'))
            if need_cred and not cid:
                raise HTTPException(422,'Sélectionner un identifiant '+kind.upper()+' du coffre')
            if cid:
                with db.session() as check_con:
                    cred=check_con.execute("SELECT kind FROM credentials WHERE id=?",(cid,)).fetchone()
                if not cred or cred['kind']!=kind:
                    raise HTTPException(422,'Le compte sélectionné doit être une connexion '+kind.upper())
            if connection_mode=='vault' and typ in ('ssh','sftp','ansible') and not step['config'].get('ssh_server_id'):
                raise HTTPException(422,'Sélectionner un serveur SSH de l’inventaire')
            if connection_mode=='manual' and typ=='email':
                if not step['config'].get('host') or not step['config'].get('from'):
                    raise HTTPException(422,'SMTP manuel : serveur et expéditeur obligatoires')
            if connection_mode=='manual' and typ=='http' and not step['config'].get('url'):
                raise HTTPException(422,'API manuelle : URL obligatoire')
        if step.get('type') in ('ssh','sftp','ansible') and step['config'].get('ssh_server_id'):
            try:
                ssh_inventory.server(step['config']['ssh_server_id'])
            except ssh_inventory.InventoryError as exc:
                raise HTTPException(422,str(exc)) from None
        if not 1 <= len(str(step.get('name',''))) <= 120:
            raise HTTPException(422,'Nom d’étape invalide')
        if int(step.get('retries',0)) not in range(0,6):
            raise HTTPException(422,'5 tentatives de reprise maximum')
    for step in steps:
        for edge in ('on_success','on_failure'):
            value=step.get(edge)
            if value and value not in ids|{'END','FAIL'}:
                raise HTTPException(422,f'Branche {edge} : étape inconnue {value}')
    acl = payload.get('acl_json',{})
    acl_keys=set(security.JOB_PERMISSIONS)|{'user_'+p for p in security.JOB_PERMISSIONS}
    if not isinstance(acl,dict) or set(acl)-acl_keys or any(
        not isinstance(values,list) or len(values)>100 or any(
            not isinstance(v,str) or not v.strip() or len(v)>120 for v in values
        ) for values in acl.values()
    ):
        raise HTTPException(422,'ACL invalides')
    for key,values in acl.items():
        if key.startswith('user_') and any(not re.fullmatch(r'[1-9][0-9]{0,17}',v) for v in values):
            raise HTTPException(422,'Identifiant utilisateur ACL invalide')
    schedule = payload.get('schedule_json',{})
    if not isinstance(schedule,dict):
        raise HTTPException(422,'Planification invalide')
    try:
        next_run = scheduler.check_schedule(schedule) if payload.get('enabled',True) else None
    except (ValueError,KeyError) as exc:
        raise HTTPException(422,'Planification: '+str(exc))
    notice=payload.get('notification_json',{})
    if not isinstance(notice,dict) or set(notice)-{'enabled','credential_id','recipients','on_success','on_failure'}:
        raise HTTPException(422,'Configuration des notifications invalide')
    if notice.get('enabled'):
        if type(notice.get('on_success',False)) is not bool or type(notice.get('on_failure',False)) is not bool:
            raise HTTPException(422,'Choix du statut à notifier invalide')
        if not (notice.get('on_success') or notice.get('on_failure')):
            raise HTTPException(422,'Sélectionner réussite et/ou échec pour les notifications')
        recipients=str(notice.get('recipients') or '').strip()
        emails=[v.strip() for v in recipients.split(',')]
        if not 1<=len(emails)<=5 or any(
            not re.fullmatch(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}', email)
            for email in emails
        ):
            raise HTTPException(422,'Notifications : 1 à 5 adresses e-mail valides, séparées par des virgules')
        try:
            smtp_id=int(notice.get('credential_id'))
        except (TypeError,ValueError):
            raise HTTPException(422,'Notifications : choisir une connexion SMTP du coffre') from None
        with db.session() as test_con:
            smtp=test_con.execute('SELECT kind FROM credentials WHERE id=?',(smtp_id,)).fetchone()
        if not smtp or smtp['kind']!='smtp':
            raise HTTPException(422,'Notifications : connexion SMTP introuvable')
        notice={'enabled':True,'credential_id':smtp_id,'recipients':','.join(emails),
                'on_success':notice['on_success'],'on_failure':notice['on_failure']}
    else:
        notice={}
    folder=folder_path(payload.get('folder','Général'))
    return {
        'name':name,
        'description':str(payload.get('description',''))[:2000],
        'folder':folder,
        'tags_json':json.dumps([str(x).strip()[:40] for x in payload.get('tags_json',[]) if str(x).strip()][:20],ensure_ascii=False),
        'acl_json':json.dumps({k:list(dict.fromkeys(g.strip().lower() for g in values)) for k,values in acl.items()},ensure_ascii=False),
        'steps_json':json.dumps(steps,ensure_ascii=False),
        'schedule_json':json.dumps(schedule,ensure_ascii=False),
        'notification_json':json.dumps(notice,ensure_ascii=False),
        'enabled':int(bool(payload.get('enabled',True))),
        'next_run_at':next_run,
    }


def get_job(con,job_id):
    row=con.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
    if not row: raise HTTPException(404,'Workflow introuvable')
    return db.obj(row,'tags_json','acl_json','steps_json','schedule_json','notification_json')


@app.get('/api/catalog')
def task_catalog(request: Request):
    security.require(request)
    return {'available':[
      {'type':'shell','category':'Scripts','name':'Bash local'},
      {'type':'powershell','category':'Scripts','name':'PowerShell local'},
      {'type':'ssh','category':'Scripts','name':'SSH / Windows distant'},
      {'type':'ansible','category':'Infrastructure','name':'Ansible Playbook sur runner SSH'},
      {'type':'matrix','category':'Messagerie','name':'Message Matrix'},
      {'type':'proxmox','category':'Infrastructure','name':'Proxmox inventaire et actions encadrées'},
      {'type':'agent','category':'Agents','name':'Agent Linux/Windows : scripts, services, inventaire, disques, processus'},
      {'type':'directory','category':'Annuaire','name':'LDAP / Active Directory : lecture, utilisateurs, groupes et comptes'},
      {'type':'email','category':'Messagerie','name':'SMTP'},
      {'type':'sftp','category':'Transferts','name':'SFTP'},
      {'type':'file','category':'Fichiers','name':'Opérations fichiers dans transfers/'},
      {'type':'ftp','category':'Transferts','name':'FTP/FTPS'},
      {'type':'http','category':'API','name':'HTTP / REST'},
      {'type':'set_variable','category':'Logique','name':'Variable'},
      {'type':'delay','category':'Logique','name':'Attente'},
      {'type':'data','category':'Données','name':'JSON : sélection / formatage ; CSV ↔ JSON'}
    ],'roadmap_document':'docs/FEATURE-CATALOG.md'}


@app.get('/api/proxmox/cas')
def list_proxmox_cas(request: Request):
    security.require(request,role='admin')
    return {'items':proxmox_cas.list_public()}


@app.post('/api/proxmox/cas')
def upload_proxmox_ca(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    if not isinstance(payload,dict) or set(payload)-{'pem_text','der_base64'}:
        raise HTTPException(422,'Certificat CA Proxmox : données invalides')
    try:
        result=proxmox_cas.import_public(
            pem_text=payload.get('pem_text'),der_base64=payload.get('der_base64')
        )
    except proxmox_cas.ProxmoxCAError as exc:
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'proxmox.ca.import',result['id'],str(result['certificate_count'])+' CA')
    return result


@app.get('/api/datacenters')
def list_datacenters(request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        rows=con.execute(
            'SELECT id,name,url,credential_id,kind,ca_cert,skip_tls_verification,created_at FROM datacenters ORDER BY name'
        ).fetchall()
    return {'items':[dict(row) for row in rows]}


def _datacenter_fields(payload, con, *, existing=None):
    name=str(payload.get('name','')).strip()
    kind=str(payload.get('kind',existing['kind'] if existing else 'cluster'))
    if not 1<=len(name)<=100 or kind not in ('cluster','node'):
        raise HTTPException(422,'Nom (1 à 100 caractères) ou type de cible Proxmox invalide')
    try:
        origin=integrations.authorized_origin(
            payload.get('url'),config.PROXMOX_ALLOWED_HOSTS,admin_proxmox=True
        )
    except integrations.IntegrationError as exc:
        raise HTTPException(422,str(exc)) from None
    skip_tls=payload.get('skip_tls_verification',False)
    if type(skip_tls) is not bool:
        raise HTTPException(422,'Ignorer la vérification TLS : valeur booléenne attendue')
    ca_id=payload.get('ca_cert','')
    if not isinstance(ca_id,str):
        raise HTTPException(422,'Identifiant de CA Proxmox invalide')
    if ca_id:
        try:
            proxmox_cas.filename(ca_id)
        except proxmox_cas.ProxmoxCAError as exc:
            raise HTTPException(422,str(exc)) from None
    username=payload.get('token_username')
    token=payload.get('token_secret')
    if username is not None or token is not None:
        username=str(username or '').strip()
        token=str(token or '')
        if (not re.fullmatch(r'[a-zA-Z0-9_.-]+@[a-zA-Z0-9_.-]+![a-zA-Z0-9_.-]+',username)
                or not 8<=len(token)<=1024 or '\n' in token or '\r' in token):
            raise HTTPException(
                422,'Token Proxmox : renseigner user@realm!tokenname et son secret (8 à 1024 caractères)'
            )
        payload_credentials=connections.normalize('proxmox',{
            'url':origin,'username':username,'token':token,'ca_cert':ca_id,
            'skip_tls_verification':skip_tls
        },is_new=True)
        # The credentials remain in the encrypted vault; never return the secret.
        vault_name='Proxmox - '+name[:80]+' - '+secrets.token_hex(4)
        cursor=con.execute(
            'INSERT INTO credentials (name,kind,encrypted_payload,created_at,updated_at) VALUES (?,?,?,?,?)',
            (vault_name,'proxmox',security.encrypt(payload_credentials),db.now(),db.now())
        )
        credential_id=cursor.lastrowid
    else:
        try:
            credential_id=int(payload.get('credential_id',existing['credential_id'] if existing else None))
        except (TypeError,ValueError):
            raise HTTPException(422,'Choisir un token du coffre ou saisir un nouveau token') from None
        row=con.execute('SELECT kind,encrypted_payload FROM credentials WHERE id=?',(credential_id,)).fetchone()
        if not row or row['kind'] not in ('proxmox','api'):
            raise HTTPException(422,'Connexion Proxmox du coffre introuvable')
        values=security.decrypt(row['encrypted_payload'])
        saved_url=values.get('url') or values.get('base_url')
        if not saved_url:
            raise HTTPException(422,'Le profil du token doit contenir une URL HTTPS Proxmox')
        try:
            saved=integrations.authorized_origin(saved_url,config.PROXMOX_ALLOWED_HOSTS,
                                                  admin_proxmox=True)
        except integrations.IntegrationError as exc:
            raise HTTPException(422,str(exc)) from None
        if saved.lower().rstrip('/') != origin.lower().rstrip('/'):
            raise HTTPException(422,
                'L’URL du datacenter et celle du token du coffre doivent correspondre. '
                'Choisir un autre token ou en créer un pour ce serveur.')
    return name,kind,origin,credential_id,ca_id,skip_tls


@app.post('/api/datacenters')
def add_datacenter(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        name,kind,origin,credential_id,ca_id,skip_tls=_datacenter_fields(payload,con)
        try:
            cur=con.execute(
                'INSERT INTO datacenters(name,url,credential_id,kind,ca_cert,skip_tls_verification,created_at) '
                'VALUES (?,?,?,?,?,?,?)',
                (name,origin,credential_id,kind,ca_id,int(skip_tls),db.now())
            )
        except db.sqlite3.IntegrityError:
            raise HTTPException(409,'Nom de datacenter déjà enregistré') from None
        dc_id=cur.lastrowid
    db.audit(user['username'],'datacenter.create',dc_id,name+' ('+kind+')')
    return {'id':dc_id}


@app.put('/api/datacenters/{dc_id}')
def edit_datacenter(dc_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        old=con.execute('SELECT * FROM datacenters WHERE id=?',(dc_id,)).fetchone()
        if not old:
            raise HTTPException(404,'Serveur/cluster Proxmox introuvable')
        name,kind,origin,credential_id,ca_id,skip_tls=_datacenter_fields(payload,con,existing=old)
        try:
            con.execute('UPDATE datacenters SET name=?,url=?,credential_id=?,kind=?,ca_cert=?,skip_tls_verification=? WHERE id=?',
                        (name,origin,credential_id,kind,ca_id,int(skip_tls),dc_id))
        except db.sqlite3.IntegrityError:
            raise HTTPException(409,'Nom de datacenter déjà enregistré') from None
    db.audit(user['username'],'datacenter.update',dc_id,name+' ('+kind+')')
    return {'ok':True,'id':dc_id}


@app.get('/api/datacenters/{dc_id}/test')
def test_datacenter(dc_id:int,request:Request):
    security.require(request,role='admin')
    dc=integrations.configured_datacenter(dc_id)
    values=engine.executor.credential(dc['credential_id'])
    values=dict(values,url=dc['url'])
    if dc.get('ca_cert'):
        values['ca_cert']=dc['ca_cert']
    values['skip_tls_verification']=bool(dc.get('skip_tls_verification',False))
    try:
        return connection_tests.proxmox(values,options={'check_nodes':True})
    except (connection_tests.ConnectionTestError,integrations.IntegrationError,
            proxmox_cas.ProxmoxCAError) as exc:
        raise HTTPException(422,str(exc)) from None


@app.get('/api/datacenters/{dc_id}/discover')
def discover_datacenter(dc_id:int,request:Request):
    security.require(request,role='admin')
    try:
        dc=integrations.configured_datacenter(dc_id)
        cred=engine.executor.credential(dc['credential_id'])
        result=integrations.discover_datacenter(dc,cred)
    except integrations.IntegrationError as exc:
        raise HTTPException(422,str(exc))
    except Exception as exc:
        raise HTTPException(502,'Proxmox API indisponible : '+type(exc).__name__)
    return {'datacenter':dc['name'],'resources':result}


@app.get('/api/datacenters/{dc_id}/agent-nodes')
def preview_cluster_agent_nodes(dc_id:int,request:Request,domain_suffix:str=''):
    security.require(request,role='admin')
    try:
        return proxmox_fleet.preview(dc_id,domain_suffix)
    except (proxmox_fleet.FleetError,integrations.IntegrationError) as exc:
        raise HTTPException(422,str(exc)) from None


@app.post('/api/datacenters/{dc_id}/ssh-group')
def sync_proxmox_ssh_group(dc_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        result=proxmox_fleet.sync_group(dc_id,payload)
    except (proxmox_fleet.FleetError,integrations.IntegrationError,
            db.sqlite3.IntegrityError) as exc:
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'proxmox.ssh-group.sync',dc_id,
             'groupe='+str(result['group_id'])+' noeuds='+str(result['count']))
    return result


@app.post('/api/datacenters/{dc_id}/agents/deploy')
def deploy_proxmox_cluster_agents(dc_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        result=proxmox_fleet.deploy(dc_id,payload,user['username'])
    except (proxmox_fleet.FleetError,integrations.IntegrationError,
            ssh_inventory.InventoryError) as exc:
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'proxmox.agent-batch.queued',dc_id,
             'lot='+str(result['batch_id'])+' noeuds='+str(result['total']))
    return result


@app.delete('/api/datacenters/{dc_id}')
def delete_datacenter(dc_id:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        row=con.execute('SELECT name FROM datacenters WHERE id=?',(dc_id,)).fetchone()
        if not row:raise HTTPException(404,'Datacenter introuvable')
        con.execute('DELETE FROM datacenters WHERE id=?',(dc_id,))
    db.audit(user['username'],'datacenter.delete',dc_id,row['name'])
    return {'ok':True}



# Folders use stable slash-delimited paths; deleting a folder never deletes workflows.
def folder_path(value):
    path = str(value or '').strip()
    parts = path.split('/')
    if not path or len(path)>150 or len(parts)>12 or any(
        not part or part in ('.','..') or len(part)>70 or any(ord(c)<32 for c in part)
        for part in parts
    ):
        raise HTTPException(422,'Chemin de dossier invalide')
    return path


def known_folders(con):
    paths={'Général'}
    for row in con.execute('SELECT path FROM workflow_folders UNION SELECT folder AS path FROM jobs'):
        raw=row['path']
        if not raw: continue
        parts=raw.split('/')
        for i in range(1,len(parts)+1):
            paths.add('/'.join(parts[:i]))
    return paths


@app.get('/api/folders')
def list_folders(request:Request):
    user=security.require(request)
    with db.session() as con:
        rows=con.execute('SELECT * FROM jobs').fetchall()
        allowed=[db.obj(row,'tags_json','acl_json','steps_json','schedule_json','notification_json') for row in rows]
        allowed=[job for job in allowed if security.can_job(user,job,'view')]
        if user['role']=='admin':
            paths=known_folders(con)
        else:
            paths={'Général'}
            for job in allowed:
                parts=job['folder'].split('/')
                paths.update('/'.join(parts[:i]) for i in range(1,len(parts)+1))
        counts={}
        for job in allowed:
            counts[job['folder']]=counts.get(job['folder'],0)+1
    return {'items':[{'path':p,'name':p.rsplit('/',1)[-1],
            'parent':p.rsplit('/',1)[0] if '/' in p else '',
            'count':counts.get(p,0),'depth':p.count('/')} for p in sorted(paths,key=lambda x:tuple((part.casefold(),part) for part in x.split('/')))]}


from . import permission_history


@app.get('/api/admin/permission-history')
def read_permission_history(request:Request,scope:str='',target:str='',page:int=1):
    security.require(request,role='admin')
    if scope not in ('','folder','workflow') or len(target)>150 or page<1 or page>100000:
        raise HTTPException(422,'Filtres invalides')
    filters=[]; args=[]
    if scope: filters.append('scope=?');args.append(scope)
    if target: filters.append('target=?');args.append(target)
    where=' WHERE '+' AND '.join(filters) if filters else ''
    with db.session() as con:
        total=con.execute('SELECT COUNT(*) FROM permission_history'+where,args).fetchone()[0]
        rows=con.execute('SELECT * FROM permission_history'+where+' ORDER BY id DESC LIMIT 50 OFFSET ?',args+[(page-1)*50]).fetchall()
    return {'items':[db.obj(r,'changes_json') for r in rows],'page':page,'pages':max(1,(total+49)//50)}


@app.get('/api/admin/folder-permissions')
def read_folder_permissions(path:str,request:Request):
    security.require(request,role='admin')
    path=folder_path(path)
    with db.session() as con:
        if path not in known_folders(con): raise HTTPException(404,'Dossier introuvable')
        row=con.execute('SELECT acl_json FROM folder_permissions WHERE path=?',(path,)).fetchone()
        parents=[]
        parts=path.split('/')
        for i in range(1,len(parts)):
            parent='/'.join(parts[:i])
            grant=con.execute('SELECT acl_json FROM folder_permissions WHERE path=?',(parent,)).fetchone()
            if grant: parents.append({'path':parent,'acl':security.effective_acl(grant[0])})
    return {'path':path,'acl':security.effective_acl(row[0] if row else {}),'parents':parents}


@app.put('/api/admin/folder-permissions')
def save_folder_permissions(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    path=folder_path(payload.get('path'))
    acl=payload.get('acl')
    keys={prefix+action for prefix in ('','user_') for action in security.JOB_PERMISSIONS}
    if not isinstance(acl,dict) or set(acl)!=keys:
        raise HTTPException(422,'Permissions invalides')
    for key,values in acl.items():
        if not isinstance(values,list) or len(values)>100 or any(not isinstance(v,str) or not v.strip() or len(v)>255 or (key.startswith('user_') and (not v.isascii() or not v.isdecimal() or len(v)>18 or int(v)<=0)) for v in values):
            raise HTTPException(422,'Identifiants de permissions invalides')
        acl[key]=list(dict.fromkeys(v.strip() for v in values))
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if path not in known_folders(con): raise HTTPException(404,'Dossier introuvable')
        previous=con.execute('SELECT acl_json FROM folder_permissions WHERE path=?',(path,)).fetchone()
        permission_history.record(con,'folder',path,user['username'],previous[0] if previous else {},acl)
        con.execute('INSERT INTO folder_permissions(path,acl_json) VALUES (?,?) ON CONFLICT(path) DO UPDATE SET acl_json=excluded.acl_json',(path,json.dumps(acl)))
    db.audit(user['username'],'folder.permissions',path,'Droits directs mis à jour')
    return {'path':path,'acl':acl}


@app.post('/api/folders')
def create_folder(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    parent=str(payload.get('parent') or '').strip()
    name=folder_path(payload.get('name',''))
    if '/' in name: raise HTTPException(422,'Un nom de dossier ne peut pas contenir /')
    with db.session() as con:
        if parent:
            parent=folder_path(parent)
            if parent not in known_folders(con): raise HTTPException(404,'Dossier parent introuvable')
        path=folder_path(parent+'/'+name if parent else name)
        if path in known_folders(con): raise HTTPException(409,'Ce dossier existe déjà')
        con.execute('INSERT INTO workflow_folders (path,created_at) VALUES (?,?)',(path,db.now()))
    db.audit(user['username'],'folder.create',path)
    return {'path':path}


@app.put('/api/folders')
def rename_folder(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    old=folder_path(payload.get('path',''))
    name=folder_path(payload.get('name',''))
    if '/' in name or old=='Général': raise HTTPException(422,'Renommage de dossier interdit')
    prefix=old.rsplit('/',1)[0]+'/' if '/' in old else ''
    new=folder_path(prefix+name)
    with db.session() as con:
        paths=known_folders(con)
        if old not in paths: raise HTTPException(404,'Dossier introuvable')
        subtree={p for p in paths if p==old or p.startswith(old+'/')}
        destinations={new+p[len(old):] for p in subtree}
        if (paths-subtree)&destinations: raise HTTPException(409,'Collision avec un dossier existant')
        for src in subtree:
            con.execute('UPDATE folder_permissions SET path=? WHERE path=?',(new+src[len(old):],src))
        rows=con.execute('SELECT path FROM workflow_folders').fetchall()
        for row in rows:
            src=row['path']
            if src in subtree:
                con.execute('UPDATE workflow_folders SET path=? WHERE path=?',(new+src[len(old):],src))
        con.execute("UPDATE jobs SET folder=?||substr(folder, length(?)+1) WHERE folder=? OR substr(folder,1,length(?)+1)=?||'/'",
                    (new,old,old,old,old))
    db.audit(user['username'],'folder.rename',old,new)
    return {'path':new}


@app.delete('/api/folders')
def remove_folder(request:Request,path:str):
    user=security.require(request,role='admin',mutate=True)
    old=folder_path(path)
    if old=='Général': raise HTTPException(422,'Dossier Général protégé')
    with db.session() as con:
        if old not in known_folders(con): raise HTTPException(404,'Dossier introuvable')
        parent=old.rsplit('/',1)[0] if '/' in old else 'Général'
        con.execute("UPDATE jobs SET folder=? WHERE folder=? OR substr(folder,1,length(?)+1)=?||'/'",(parent,old,old,old))
        con.execute("DELETE FROM folder_permissions WHERE path=? OR substr(path,1,length(?)+1)=?||'/'",(old,old,old))
        con.execute("DELETE FROM workflow_folders WHERE path=? OR substr(path,1,length(?)+1)=?||'/'",(old,old,old))
    db.audit(user['username'],'folder.delete',old,'workflows déplacés vers '+parent)
    return {'ok':True,'moved_to':parent}



@app.get('/api/admin/ldap')
def get_admin_ldap(request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        saved=con.execute('SELECT 1 FROM ldap_settings WHERE id=1').fetchone() is not None
    return dict(ldap_settings.public(), source='administration' if saved else '.env', insecure_tls_allowed=config.ALLOW_INSECURE_LDAP_TLS)


@app.put('/api/admin/ldap')
def put_admin_ldap(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        values=ldap_settings.merge(payload)
    except ldap_settings.LDAPSettingsError as exc:
        raise HTTPException(422,str(exc)) from None
    ldap_settings.save(values)
    db.audit(user['username'],'ldap.settings.update','ldap','configuration protégée')
    return ldap_settings.public(values)


@app.post('/api/admin/ldap/ca')
def upload_ldap_ca(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        if set(payload)-{'pem','der_base64'}:
            raise ldap_settings.LDAPSettingsError('Champs du certificat CA non reconnus')
        result=ldap_settings.import_ca(pem_text=payload.get('pem'),
                                       der_base64=payload.get('der_base64'))
    except ldap_settings.LDAPSettingsError as exc:
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'ldap.ca.import',result['fingerprint_sha256'][:16],
             str(result['certificate_count'])+' certificat(s) publics')
    return result


@app.post('/api/admin/ldap/test')
def test_admin_ldap(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        values=ldap_settings.merge(payload.get('settings',{}))
        result=ldap_settings.test(values,payload.get('test_user',''))
    except ldap_settings.LDAPSettingsError as exc:
        db.audit(user['username'],'ldap.settings.test.failed','ldap','lecture seule')
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'ldap.settings.test','ldap','lecture seule')
    return result


@app.get('/api/directory/groups')
def lookup_directory_groups(request:Request,q:str=''):
    security.require(request,role='admin')
    q=q.strip()[:80]
    with db.session() as con:
        found={name.lower():{'name':name,'source':'Utilisateurs connus','dn':''}
            for row in con.execute('SELECT groups_json FROM users')
            for name in json.loads(row['groups_json'] or '[]') if name and not name.casefold().startswith(local_accounts.PREFIX)}
        for g in con.execute('SELECT name FROM local_groups WHERE enabled=1'):
            key=local_accounts.PREFIX+g['name']
            found[key]={'name':key,'source':'Groupe local','dn':''}
    warning=''
    settings=ldap_settings.current()
    if settings['enabled'] and settings['uri'] and settings['group_base_dn']:
        try:
            from ldap3 import Server, Connection, SUBTREE, NONE
            from ldap3.utils.conv import escape_filter_chars
            if not (settings['uri'].startswith('ldaps://') or settings['starttls']):
                raise ValueError('LDAPS ou STARTTLS obligatoire')
            server=Server(settings['uri'],tls=ldap_settings.tls_for(settings),connect_timeout=6,get_info=NONE)
            conn=Connection(server,user=settings['bind_dn'],password=settings['bind_password'],
                            auto_bind=not settings['starttls'],receive_timeout=8,check_names=False)
            if settings['starttls']:
                conn.open()
                if not conn.start_tls() or not conn.bind(): raise ValueError('Bind LDAP refusé')
            filt='(|(objectClass=group)(objectClass=groupOfNames)(objectClass=groupOfUniqueNames)(objectClass=posixGroup))'
            if q:
                filt='(&'+filt+'(cn=*'+escape_filter_chars(q)+'*))'
            conn.search(settings['group_base_dn'],filt,SUBTREE,attributes=['cn','description'],size_limit=100)
            for item in conn.entries:
                name=str(item.cn.value or '') if 'cn' in item else ''
                if name and not name.casefold().startswith(local_accounts.PREFIX): found[name.lower()]={'name':name,'dn':item.entry_dn,'source':'LDAP'}
            conn.unbind()
        except Exception as exc:
            warning='Recherche LDAP indisponible : '+type(exc).__name__
    items=sorted((v for v in found.values() if not q or q.casefold() in v['name'].casefold()),
                 key=lambda x:x['name'].casefold())[:100]
    return {'items':items,'warning':warning}


from . import planning


@app.get('/api/planning')
def planning_forecast(request:Request,hours:int=24,page:int=1,page_size:int=50,q:str='',folder:str='',mode:str=''):
    user=security.require(request)
    if hours not in (6,24,48,72,168) or page<1 or page_size not in (15,50,100,200) or len(q)>120 or len(folder)>300 or mode not in ('','cron','interval','once'):
        raise HTTPException(422,'Filtres de planification invalides')
    with db.session() as con:
        jobs=[db.obj(r,'acl_json','schedule_json','tags_json') for r in con.execute('SELECT id,name,folder,enabled,next_run_at,acl_json,schedule_json,tags_json FROM jobs')]
    visible=[j for j in jobs if security.can_job(user,j,'view')]
    selected=[j for j in visible if (not folder or j['folder']==folder or j['folder'].startswith(folder+'/'))
              and (not q or q.casefold() in (' '.join([j['name'],j['folder'],*j['tags_json']])).casefold())]
    if mode:
        selected=[j for j in selected if j['schedule_json'].get('mode')==mode or (mode=='cron' and not j['schedule_json'].get('mode') and j['schedule_json'].get('cron'))]
    result=planning.forecast(selected,hours)
    pages=max(1,(result['total']+page_size-1)//page_size)
    page=min(page,pages)
    result['items']=result['items'][(page-1)*page_size:page*page_size]
    return dict(result,page=page,pages=pages,page_size=page_size,
                folders=sorted({j['folder'] for j in visible}))


from . import execution_policy


@app.get('/api/admin/execution-policy')
def get_execution_policy(request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        jobs=[dict(r) for r in con.execute("SELECT j.id,j.name,j.folder,COALESCE(p.priority,0) AS priority,COALESCE(p.resource,'') AS resource FROM jobs j LEFT JOIN execution_policies p ON p.job_id=j.id ORDER BY j.folder,j.name")]
        return {'settings':execution_policy.settings(con),'jobs':jobs}


@app.put('/api/admin/execution-policy')
def put_execution_policy(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: result=execution_policy.save_settings(payload)
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'execution.policy','global',str(payload))
    return result


@app.put('/api/admin/execution-policy/{job_id}')
def put_job_execution_policy(job_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: execution_policy.save_policy(job_id,payload)
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'execution.policy',job_id,str(payload))
    return {'ok':True}


@app.get('/api/jobs')
def list_jobs(request: Request):
    user=security.require(request)
    with db.session() as con:
        rows=con.execute('SELECT * FROM jobs ORDER BY updated_at DESC,id DESC').fetchall()
    jobs=[db.obj(row,'tags_json','acl_json','steps_json','schedule_json','notification_json') for row in rows]
    return {'items':[dict(j,permissions=security.job_permissions(user,j)) for j in jobs if security.can_job(user,j,'view')]}


@app.get('/api/jobs/{job_id}')
def read_job(job_id: int, request: Request):
    user=security.require(request)
    with db.session() as con:
        job=get_job(con,job_id)
    if not security.can_job(user,job): raise HTTPException(403,'Accès refusé')
    return job


from . import workflow_versions


@app.get('/api/jobs/{job_id}/versions')
def list_workflow_versions(job_id:int,request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        job=get_job(con,job_id)
        rows=con.execute('SELECT revision,actor,comment,created_at,snapshot FROM workflow_versions WHERE job_id=? ORDER BY revision DESC',(job_id,)).fetchall()
        current=workflow_versions.snapshot(job)
    return {'items':[dict(revision=r['revision'],actor=r['actor'],comment=r['comment'],created_at=r['created_at'],
                         matches_current=json.loads(r['snapshot'])==current) for r in rows]}


@app.get('/api/jobs/{job_id}/versions/{revision}')
def read_workflow_version(job_id:int,revision:int,request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        job=get_job(con,job_id)
        row=con.execute('SELECT * FROM workflow_versions WHERE job_id=? AND revision=?',(job_id,revision)).fetchone()
        if not row: raise HTTPException(404,'Version introuvable')
    return {'revision':revision,'snapshot':json.loads(row['snapshot']),'current':workflow_versions.snapshot(job)}


@app.post('/api/jobs/{job_id}/versions/{revision}/restore')
def restore_workflow_version(job_id:int,revision:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        old=get_job(con,job_id)
        row=con.execute('SELECT snapshot FROM workflow_versions WHERE job_id=? AND revision=?',(job_id,revision)).fetchone()
        if not row: raise HTTPException(404,'Version introuvable')
        payload=json.loads(row['snapshot'])
        payload['acl_json']=old['acl_json']
        # Never resume a historical automatic schedule without review.
        payload['enabled']=False
        fields=validate_job(payload)
        try:
            dependencies.validate(con,json.loads(fields['schedule_json']),job_id=job_id)
        except dependencies.DependencyError as exc:
            raise HTTPException(422,str(exc)) from None
        workflow_versions.record(con,old,user['username'],'Avant restauration')
        con.execute('UPDATE jobs SET name=:name,description=:description,folder=:folder,tags_json=:tags_json,steps_json=:steps_json,schedule_json=:schedule_json,notification_json=:notification_json,enabled=:enabled,next_run_at=:next_run_at,updated_at=:updated_at WHERE id=:id',
                    dict(fields,id=job_id,updated_at=db.now()))
        new_revision=workflow_versions.record(con,get_job(con,job_id),user['username'],'Restauration de la version '+str(revision))
    db.audit(user['username'],'job.restore',job_id,str(revision))
    return {'revision':new_revision,'enabled':False}


@app.post('/api/jobs')
def create_job(payload: dict[str,Any], request: Request):
    user=security.require(request,role='admin',mutate=True)
    fields=validate_job(payload)
    with db.session() as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            dependencies.validate(con,json.loads(fields['schedule_json']))
        except dependencies.DependencyError as exc:
            raise HTTPException(422,str(exc)) from None
        cur=con.execute('INSERT INTO jobs (name,description,folder,tags_json,acl_json,steps_json,schedule_json,notification_json,enabled,next_run_at,created_by,created_at,updated_at) '
                        'VALUES (:name,:description,:folder,:tags_json,:acl_json,:steps_json,:schedule_json,:notification_json,:enabled,:next_run_at,:created_by,:created_at,:updated_at)',
                        dict(fields,created_by=user['username'],created_at=db.now(),updated_at=db.now()))
        id_=cur.lastrowid
        workflow_versions.record(con,get_job(con,id_),user['username'],'Création')
    db.audit(user['username'],'job.create',id_,fields['name'])
    return {'id':id_}


@app.put('/api/jobs/{job_id}')
def update_job(job_id: int,payload:dict[str,Any],request: Request):
    user=security.require(request,role='operator',mutate=True)
    fields=validate_job(payload)
    with db.session() as con:
        con.execute("BEGIN IMMEDIATE")
        old=get_job(con,job_id)
        if not security.can_job(user,old,'edit'): raise HTTPException(403,'Modification interdite')
        # Cross-workflow automatic execution is an administrative action.
        new_schedule=json.loads(fields['schedule_json'])
        if user['role'] != 'admin' and (
            scheduler.schedule_mode(old['schedule_json']) == 'dependency'
            or scheduler.schedule_mode(new_schedule) == 'dependency'):
            raise HTTPException(403,'Dépendances entre workflows : administrateur requis')
        try:
            dependencies.validate(con,new_schedule,job_id=job_id)
        except dependencies.DependencyError as exc:
            raise HTTPException(422,str(exc)) from None
        # A folder move can grant inherited access to other principals.
        if user['role'] != 'admin' and fields['folder']!=old['folder']:
            raise HTTPException(403,'Déplacement de workflow réservé aux administrateurs')
        # Operators cannot grant new ACLs or edit existing ACLs, only admins.
        if user['role'] != 'admin':
            if any(s.get('type') in ('proxmox','agent','directory') for s in old['steps_json']+payload['steps_json']):
                raise HTTPException(403,'Seul un administrateur peut modifier les étapes Proxmox')
            # Executable definitions are privileged even without explicit vault
            # credentials (local scripts, agents, file access, API defaults).
            # Only administrators can change them or their automatic triggers.
            if json.loads(fields['steps_json'])!=old['steps_json'] or new_schedule!=old['schedule_json'] or fields['enabled']!=old['enabled']:
                raise HTTPException(403,'Modification des étapes ou de la planification réservée aux administrateurs')
            fields['acl_json']=json.dumps(old['acl_json'],ensure_ascii=False)
            fields['notification_json']=json.dumps(old.get('notification_json') or {},ensure_ascii=False)
            existing_creds={step['id']:str(step.get('config',{}).get('credential_id') or '') for step in old['steps_json']}
            for step in payload['steps_json']:
                current=str(step.get('config',{}).get('credential_id') or '')
                if current != existing_creds.get(step['id'],''):
                    raise HTTPException(403,'Seul un administrateur peut attribuer ou changer un identifiant de coffre')
        permission_history.record(con,'workflow',job_id,user['username'],old['acl_json'],json.loads(fields['acl_json']))
        workflow_versions.record(con,old,user['username'],'État avant modification')
        con.execute('UPDATE jobs SET name=:name,description=:description,folder=:folder,tags_json=:tags_json,acl_json=:acl_json,steps_json=:steps_json,schedule_json=:schedule_json,notification_json=:notification_json,enabled=:enabled,next_run_at=:next_run_at,updated_at=:updated_at WHERE id=:id',
                    dict(fields,id=job_id,updated_at=db.now()))
        workflow_versions.record(con,get_job(con,job_id),user['username'],str(payload.get('revision_comment') or 'Modification')[:300])
    db.audit(user['username'],'job.update',job_id,fields['name'])
    return {'ok':True}


@app.delete('/api/jobs/{job_id}')
def delete_job(job_id: int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        con.execute("BEGIN IMMEDIATE")
        job=get_job(con,job_id)
        downstream=dependencies.referenced_by(con,job_id)
        if downstream:
            raise HTTPException(409,'Ce workflow est une source de dépendance ; modifier les workflows dépendants avant de le supprimer')
        con.execute('DELETE FROM jobs WHERE id=?',(job_id,))
    db.audit(user['username'],'job.delete',job_id,job['name'])
    return {'ok':True}



def portal_row(con,form_id):
    row=con.execute('SELECT * FROM portal_forms WHERE id=?',(form_id,)).fetchone()
    if not row: raise HTTPException(404,'Formulaire introuvable')
    return row


@app.get('/api/portal/forms')
def portal_forms(request:Request):
    user=security.require(request)
    items=[]
    with db.session() as con:
        for row in con.execute('SELECT * FROM portal_forms ORDER BY id'):
            form=json.loads(row['definition_json'])
            job=get_job(con,row['job_id'])
            ready=bool(job['enabled'] and form['enabled'] and row['revision']==selfservice.revision(job))
            if ready and selfservice.allowed(form,user):
                items.append(dict(selfservice.public(form),id=row['id']))
    return {'items':items}


@app.post('/api/admin/portal/ansible-hosts')
def portal_ansible_hosts(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    if set(payload)!={'job_id','step_id'} or type(payload['job_id']) is not int or not isinstance(payload['step_id'],str):
        raise HTTPException(422,'Sélectionner un workflow et une étape Ansible')
    with db.session() as con:
        job=get_job(con,payload['job_id'])
    step=next((s for s in job['steps_json'] if s['id']==payload['step_id'] and s['type']=='ansible'),None)
    if not step: raise HTTPException(422,'Étape Ansible introuvable')
    from . import executor
    try: hosts=executor.discover_ansible_hosts(step)
    except (executor.StepError,integrations.IntegrationError) as exc:
        # Fixed messages only; never expose remote output or credentials.
        raise HTTPException(422,'Découverte impossible : vérifier la connexion SSH, ansible-inventory et le chemin de l’inventaire (aucune cible ajoutée).') from None
    except Exception:
        raise HTTPException(422,'Découverte impossible : erreur de connexion ou réponse invalide (aucune cible ajoutée).') from None
    db.audit(user['username'],'portal.inventory',job['id'],str(len(hosts))+' hôtes découverts')
    return {'items':hosts}


@app.get('/api/admin/portal/forms')
def admin_portal_forms(request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        items=[]
        for row in con.execute('SELECT * FROM portal_forms ORDER BY id'):
            job=get_job(con,row['job_id'])
            items.append(dict(json.loads(row['definition_json']),id=row['id'],job_id=row['job_id'],
                              stale=row['revision']!=selfservice.revision(job)))
    return {'items':items}


def save_portal_form(con,payload,form_id=None):
    if type(payload.get('job_id')) is not int:
        raise HTTPException(422,'Sélectionner un workflow')
    job=get_job(con,payload['job_id'])
    try: form=selfservice.normalize(payload,job)
    except selfservice.FormError as exc: raise HTTPException(422,str(exc)) from None
    values=(job['id'],json.dumps(form,ensure_ascii=False),selfservice.revision(job),db.now())
    if form_id is None:
        form_id=con.execute('INSERT INTO portal_forms(job_id,definition_json,revision,updated_at) VALUES (?,?,?,?)',values).lastrowid
    else:
        portal_row(con,form_id)
        con.execute('UPDATE portal_forms SET job_id=?,definition_json=?,revision=?,updated_at=? WHERE id=?',values+(form_id,))
    return form_id


@app.post('/api/admin/portal/forms')
def create_portal_form(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        form_id=save_portal_form(con,payload)
    db.audit(user['username'],'portal.create',form_id,'Formulaire créé')
    return {'id':form_id}


@app.put('/api/admin/portal/forms/{form_id}')
def update_portal_form(form_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        save_portal_form(con,payload,form_id)
    db.audit(user['username'],'portal.update',form_id,'Formulaire approuvé')
    return {'id':form_id}


@app.delete('/api/admin/portal/forms/{form_id}')
def delete_portal_form(form_id:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        portal_row(con,form_id)
        con.execute('DELETE FROM portal_forms WHERE id=?',(form_id,))
    db.audit(user['username'],'portal.delete',form_id,'Formulaire retiré')
    return {'ok':True}


@app.post('/api/portal/forms/{form_id}/run')
def launch_portal_form(form_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,mutate=True)
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        row=portal_row(con,form_id)
        form=json.loads(row['definition_json'])
        if not form['enabled'] or not selfservice.allowed(form,user):
            raise HTTPException(403,'Formulaire non autorisé')
        job=get_job(con,row['job_id'])
        if not job['enabled'] or row['revision']!=selfservice.revision(job):
            raise HTTPException(409,'Workflow modifié ou désactivé : nouvelle validation administrateur nécessaire')
        try: steps,inputs,reason=selfservice.snapshot(form,job,payload)
        except selfservice.FormError as exc: raise HTTPException(422,str(exc)) from None
        run_id=con.execute(
            'INSERT INTO runs (job_id,job_name,steps_snapshot,variables_json,notification_json,trigger,requested_by,queued_at,status) VALUES (?,?,?,?,?,?,?,?,?)',
            (job['id'],job['name'],json.dumps(steps,ensure_ascii=False),'{}',json.dumps(job['notification_json']),
             'portal',user['username'],db.now(),'queued')).lastrowid
        con.execute('INSERT INTO portal_requests(run_id,form_id,owner_id,form_name,inputs_json,reason,logs_allowed) VALUES (?,?,?,?,?,?,?)',
                    (run_id,form_id,user['id'],form['name'],json.dumps(inputs,ensure_ascii=False),reason,int(form['show_logs'])))
    db.audit(user['username'],'portal.run',run_id,'Formulaire #'+str(form_id))
    return {'run_id':run_id,'show_logs':form['show_logs']}


@app.get('/api/portal/requests')
def portal_requests(request:Request):
    user=security.require(request)
    with db.session() as con:
        rows=con.execute('SELECT p.*,r.status,r.queued_at,r.started_at,r.finished_at FROM portal_requests p JOIN runs r ON r.id=p.run_id WHERE p.owner_id=? AND r.requested_by=? ORDER BY p.run_id DESC LIMIT 100',(user['id'],user['username'])).fetchall()
        return {'items':[dict(run_id=r['run_id'],name=r['form_name'],status=r['status'],queued_at=r['queued_at'],finished_at=r['finished_at'],inputs=json.loads(r['inputs_json']),reason=r['reason'],show_logs=selfservice.can_view_log(con,r['run_id'],user) or user['role']=='admin') for r in rows]}


@app.post('/api/jobs/{job_id}/run')
def run_job(job_id:int,request:Request):
    user=security.require(request,role='operator',mutate=True)
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        job=get_job(con,job_id)
        folder_acls={r['path']:r['acl_json'] for r in con.execute('SELECT path,acl_json FROM folder_permissions')}
        # Authorize and snapshot in one transaction, without accepting arbitrary
        # caller-supplied variables, commands or credential overrides.
        if not security.can_job(user,job,'run',folder_acls): raise HTTPException(403,'Exécution interdite')
        from . import maintenance
        if maintenance.restoring(): raise HTTPException(503,'Restauration en cours')
        run_id=con.execute('INSERT INTO runs (job_id,job_name,steps_snapshot,variables_json,notification_json,trigger,requested_by,queued_at,status) VALUES (?,?,?,?,?,?,?,?,?)',
            (job_id,job['name'],json.dumps(job['steps_json']), '{}',json.dumps(job['notification_json']), 'manual',user['username'],db.now(),'queued')).lastrowid
    db.audit(user['username'],'job.run',job_id,'Run #'+str(run_id))
    return {'run_id':run_id}


@app.get('/api/jobs/{job_id}/webhook')
def webhook_info(job_id:int, request:Request):
    user=security.require(request,role='admin')
    with db.session() as con:
        get_job(con,job_id)
        row=con.execute('SELECT created_at FROM webhooks WHERE job_id=?',(job_id,)).fetchone()
    return {'enabled':bool(row),'created_at':row['created_at'] if row else None}


@app.post('/api/jobs/{job_id}/webhook')
def webhook_rotate(job_id:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    token=secrets.token_urlsafe(40)
    with db.session() as con:
        get_job(con,job_id)
        con.execute('INSERT INTO webhooks(job_id,token_hash,created_at) VALUES(?,?,?) '
                    'ON CONFLICT(job_id) DO UPDATE SET token_hash=excluded.token_hash,created_at=excluded.created_at',
                    (job_id,security.sha(token),db.now()))
    db.audit(user['username'],'webhook.rotate',job_id)
    return {'token':token,'path':f'/api/hooks/{job_id}'}  # shown only once


@app.delete('/api/jobs/{job_id}/webhook')
def webhook_disable(job_id:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        get_job(con,job_id)
        con.execute('DELETE FROM webhooks WHERE job_id=?',(job_id,))
    db.audit(user['username'],'webhook.disable',job_id)
    return {'ok':True}


@app.post('/api/hooks/{job_id}')
async def webhook_trigger(job_id:int,request:Request):
    token=request.headers.get('X-Origami-Webhook-Token','')
    if len(token)<24 or len(token)>200:
        raise HTTPException(401,'Token webhook manquant')
    with db.session() as con:
        row=con.execute('SELECT token_hash FROM webhooks WHERE job_id=?',(job_id,)).fetchone()
        if not row or not hmac.compare_digest(security.sha(token),row['token_hash']):
            raise HTTPException(401,'Token webhook invalide')
        job=get_job(con,job_id)
    if not job['enabled']:
        raise HTTPException(409,'Workflow désactivé')
    variables={}
    if request.headers.get('content-type','').split(';')[0]=='application/json':
        try:
            raw=await request.json()
            if isinstance(raw,dict):
                variables={str(k)[:64]:str(v)[:2000] for k,v in raw.items() if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,63}',str(k))}
                if len(variables)>50:raise HTTPException(422,'50 variables webhook maximum')
        except ValueError:
            raise HTTPException(422,'JSON invalide')
    run_id=engine.enqueue(job,'webhook','webhook',variables)
    db.audit('webhook','job.trigger',job_id,str(run_id))
    return {'run_id':run_id,'status':'queued'}


@app.get('/api/runs')
def list_runs(request:Request, page:int=1, page_size:int=200, status:str='', trigger:str='', q:str='', sort:str='date_desc', archive:str='current'):
    user=security.require(request)
    if page < 1 or page_size not in (15,50,100,200):
        raise HTTPException(422,'Pagination invalide')
    orders={'date_desc':'id DESC','date_asc':'id ASC',
            'name_asc':'job_name COLLATE NOCASE ASC, id DESC',
            'name_desc':'job_name COLLATE NOCASE DESC, id DESC',
            'status':'status ASC, id DESC'}
    if sort not in orders or len(q)>200 or len(status)>40 or len(trigger)>40:
        raise HTTPException(422,'Filtre invalide')
    try: where,params=run_history.filters(status,trigger,q,archive)
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    with db.session() as con:
        if user['role']!='admin':
            allowed=[r['id'] for r in con.execute('SELECT id,folder,acl_json FROM jobs')
                     if security.can_job(user,db.obj(r,'acl_json'),'view')]
            if not allowed:
                return {'items':[], 'total':0, 'page':1, 'page_size':page_size, 'pages':1}
            where.append('job_id IN ('+','.join('?' for _ in allowed)+')')
            params.extend(allowed)
        clause = ' WHERE '+' AND '.join(where) if where else ''
        total=con.execute('SELECT COUNT(*) FROM runs'+clause,params).fetchone()[0]
        pages=max(1,(total+page_size-1)//page_size)
        page=min(page,pages)
        rows=con.execute('SELECT id,job_id,job_name,status,trigger,requested_by,queued_at,started_at,finished_at,error,notification_status,notification_error,archived_at FROM runs'+clause+' ORDER BY '+orders[sort]+' LIMIT ? OFFSET ?',params+[page_size,(page-1)*page_size]).fetchall()
        log_ids={r['id'] for r in con.execute('SELECT id,folder,acl_json FROM jobs') if security.can_job(user,db.obj(r,'acl_json'),'logs')} if user['role']!='admin' else set()
        items=[]
        for row in rows:
            item=dict(row)
            if user['role']!='admin' and item['job_id'] not in log_ids:
                item['error']=''
                item['notification_error']=''
            items.append(item)
    return {'items':items, 'total':total, 'page':page, 'page_size':page_size, 'pages':pages}


@app.post('/api/admin/runs/archive')
def archive_run_history(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: action,where,params=run_history.cleanup_scope(payload)
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    preview=payload.get('preview',False)
    if type(preview) is not bool: raise HTTPException(422,'Aperçu invalide')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if preview:
            max_id=con.execute('SELECT COALESCE(MAX(id),0) FROM runs').fetchone()[0]
        else:
            max_id=payload.get('max_id')
            expected=payload.get('expected_count')
            if type(max_id) is not int or max_id<0 or type(expected) is not int or expected<0:
                raise HTTPException(422,'Effectuer un aperçu avant confirmation')
        where.append('id <= ?');params.append(max_id)
        clause=' WHERE '+' AND '.join(where)
        count=con.execute('SELECT COUNT(*) FROM runs'+clause,params).fetchone()[0]
        if preview: return {'count':count,'max_id':max_id}
        if count!=expected: raise HTTPException(409,'L’historique a changé : refaire un aperçu')
        stamp=db.now()
        changed=con.execute('UPDATE runs SET archived_at=?'+clause,[stamp if action=='archive' else None]+params).rowcount
        con.execute('INSERT INTO audit (actor,action,target,detail,created_at) VALUES (?,?,?,?,?)',
                    (user['username'],'runs.'+action,'history',str(changed)+' exécution(s)',stamp))
    return {'count':changed}


def resume_candidate(con,run):
    if not run or run['status']!='failed' or not run['failure_checkpoint'] or run['trigger']=='portal' or not run['job_id']:
        return None
    if con.execute('SELECT 1 FROM runs WHERE resume_parent_id=?',(run['id'],)).fetchone():
        return None
    job=con.execute('SELECT * FROM jobs WHERE id=?',(run['job_id'],)).fetchone()
    if not job or not job['enabled']:
        return None
    if json.loads(job['steps_json'])!=json.loads(run['steps_snapshot']) or json.loads(job['notification_json'])!=json.loads(run['notification_json']):
        return None
    checkpoint=json.loads(run['failure_checkpoint'])
    return checkpoint if checkpoint['step'] not in checkpoint['completed'] else None


@app.post('/api/runs/{run_id}/resume')
def resume_run(run_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    if payload.get('confirmed') is not True:
        raise HTTPException(422,'Confirmation explicite requise')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        run=con.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone()
        if not run: raise HTTPException(404,'Exécution introuvable')
        checkpoint=resume_candidate(con,run)
        if not checkpoint: raise HTTPException(409,'Reprise indisponible : historique, définition ou état incompatible')
        cur=con.execute('INSERT INTO runs (job_id,job_name,steps_snapshot,variables_json,notification_json,trigger,requested_by,queued_at,status,resume_parent_id,resume_context) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                        (run['job_id'],run['job_name'],run['steps_snapshot'],run['variables_json'],run['notification_json'],'resume',user['username'],db.now(),'queued',run_id,run['failure_checkpoint']))
        new_id=cur.lastrowid
    db.audit(user['username'],'run.resume',new_id,'Source #'+str(run_id)+' · '+checkpoint['step'])
    return {'run_id':new_id}


@app.get('/api/runs/{run_id}')
def read_run(run_id:int,request:Request, preview:bool=False):
    user=security.require(request)
    with db.session() as con:
        run=con.execute('SELECT id,job_id,job_name,status,trigger,requested_by,queued_at,started_at,finished_at,error,notification_status,notification_error,archived_at FROM runs WHERE id=?',(run_id,)).fetchone()
        if not run: raise HTTPException(404,'Exécution introuvable')
        job=con.execute('SELECT id,folder,acl_json FROM jobs WHERE id=?',(run['job_id'],)).fetchone()
        if user['role']!='admin' and not selfservice.can_view_log(con,run_id,user) and (not job or not security.can_job(user,db.obj(job,'acl_json'),'logs')):
            raise HTTPException(403,'Accès refusé')
        steps=con.execute('SELECT id,step_id,name,type,status,attempt,exit_code,output,started_at,finished_at FROM step_runs WHERE run_id=? ORDER BY id',(run_id,)).fetchall()
        portal_owned=bool(selfservice.owned(con,run_id,user))
        resume_info=None
        parent=con.execute('SELECT resume_parent_id FROM runs WHERE id=?',(run_id,)).fetchone()[0]
        if user['role']=='admin':
            candidate=resume_candidate(con,con.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone())
            if candidate: resume_info={'step':candidate['step'],'completed_count':len(candidate['completed'])}
    if preview:
        from . import console_logs
        items=[]
        for row in steps:
            item=dict(row)
            item['output_bytes']=len(item['output'].encode('utf-8'))
            item['output_preview']=item['output_bytes']>40000
            if item['output_preview']:
                item['output']=console_logs.limit_text(item['output'],40000)
            items.append(item)
        return dict(run,portal_owned=portal_owned,steps=items,resume=resume_info,resume_parent_id=parent)
    return dict(run,portal_owned=portal_owned,steps=[dict(s) for s in steps],resume=resume_info,resume_parent_id=parent)


@app.post('/api/runs/{run_id}/cancel')
def cancel_run(run_id:int,request:Request):
    user=security.require(request,mutate=True)
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        run=con.execute('SELECT job_id,status FROM runs WHERE id=?',(run_id,)).fetchone()
        if not run: raise HTTPException(404,'Exécution introuvable')
        job=con.execute('SELECT id,folder,acl_json FROM jobs WHERE id=?',(run['job_id'],)).fetchone()
        if user['role']!='admin' and not selfservice.owned(con,run_id,user) and (not job or not security.can_job(user,db.obj(job,'acl_json'),'cancel')):
            raise HTTPException(403,'Arrêt non autorisé')
        status=run['status']
        if status=='queued':
            status='cancelled'
            con.execute("UPDATE runs SET status=?,finished_at=?,error=? WHERE id=?",(status,db.now(),'Annulation avant lancement',run_id))
        elif status=='running':
            status='cancelling'
            con.execute("UPDATE runs SET status=? WHERE id=?",(status,run_id))
        elif status not in ('cancelling','cancelled'):
            raise HTTPException(409,'Exécution déjà terminée')
    db.audit(user['username'],'run.cancel',run_id,status)
    return {'status':status}


@app.get('/api/runs/{run_id}/live')
def read_live_run(run_id:int,request:Request):
    from . import live_logs
    user=security.require(request)
    with db.session() as con:
        run=con.execute('SELECT job_id,status FROM runs WHERE id=?',(run_id,)).fetchone()
        if not run: raise HTTPException(404,'Exécution introuvable')
        job=con.execute('SELECT id,folder,acl_json FROM jobs WHERE id=?',(run['job_id'],)).fetchone()
        if user['role']!='admin' and not selfservice.can_view_log(con,run_id,user) and (not job or not security.can_job(user,db.obj(job,'acl_json'),'logs')):
            raise HTTPException(403,'Accès refusé')
    return {'status':run['status'],'active':live_logs.snapshot(run_id) if run['status'] in ('running','cancelling') else None}


@app.get('/api/runs/{run_id}/steps/{step_run_id}/log')
def download_step_log(run_id:int,step_run_id:int,request:Request, inline:bool=False):
    user=security.require(request)
    with db.session() as con:
        run=con.execute('SELECT job_id FROM runs WHERE id=?',(run_id,)).fetchone()
        if not run: raise HTTPException(404,'Exécution introuvable')
        job=con.execute('SELECT id,folder,acl_json FROM jobs WHERE id=?',(run['job_id'],)).fetchone()
        if user['role']!='admin' and not selfservice.can_view_log(con,run_id,user) and (not job or not security.can_job(user,db.obj(job,'acl_json'),'logs')):
            raise HTTPException(403,'Accès refusé')
        step=con.execute('SELECT output FROM step_runs WHERE run_id=? AND id=?',(run_id,step_run_id)).fetchone()
        if not step: raise HTTPException(404,'Journal introuvable')
    return Response(content=step['output'],media_type='text/plain',
                    headers={'Content-Disposition':f'{"inline" if inline else "attachment"}; filename="run-{run_id}-step-{step_run_id}.log.txt"'})


@app.get('/api/summary')
def summary(request:Request):
    user=security.require(request)
    with db.session() as con:
        jobs=[db.obj(x,'acl_json') for x in con.execute('SELECT id,folder,acl_json,enabled FROM jobs')]
        visible={x['id'] for x in jobs if security.can_job(user,x,'view')}
        where=['archived_at IS NULL'];params=[]
        if user['role']!='admin':
            if visible:
                where.append('job_id IN ('+','.join('?' for _ in visible)+')')
                params.extend(sorted(visible))
            else:
                where.append('0')
        counts={r['status']:r['n'] for r in con.execute('SELECT status,COUNT(*) n FROM runs WHERE '+' AND '.join(where)+' GROUP BY status',params)}
    return {'jobs':len(visible),'enabled':sum(1 for j in jobs if j['id'] in visible and j['enabled']),
            'running':sum(counts.get(k,0) for k in run_history.GROUPS['active']),
            'success':counts.get('success',0),
            'failed':sum(counts.get(k,0) for k in run_history.GROUPS['errors']),
            'total':sum(counts.values()),'cancelled':counts.get('cancelled',0)}



# SSH inventory is separate from the encrypted login/key vault.
# Manual host-key onboarding: admin-only, no private credentials sent.
@app.post('/api/ssh/host-key/inspect')
def inspect_ssh_host_key(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    if set(payload)-{'host','port'}:
        raise HTTPException(422,'Paramètres SSH inconnus')
    try:
        result=host_keys.inspect(payload.get('host'),payload.get('port',22))
    except host_keys.HostKeyError as exc:
        db.audit(user['username'],'ssh.hostkey.inspect.failed','ssh','lecture seule')
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'ssh.hostkey.inspect',result['host'],'empreinte publique consultée')
    return result


@app.post('/api/ssh/host-key/approve')
def approve_ssh_host_key(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    if set(payload)-{'host','port','fingerprint','verified_out_of_band'}:
        raise HTTPException(422,'Paramètres de confiance SSH inconnus')
    db.audit(user['username'],'ssh.hostkey.approve.attempt','ssh','confirmation requise')
    try:
        result=host_keys.approve(
            payload.get('host'),payload.get('port',22),
            payload.get('fingerprint'),payload.get('verified_out_of_band',False))
    except host_keys.HostKeyError as exc:
        db.audit(user['username'],'ssh.hostkey.approve.failed','ssh','empreinte non approuvée')
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'ssh.hostkey.approve',result['host'],
             'empreinte publique '+result['fingerprint'])
    return result


@app.get('/api/ssh/inventory')
def get_ssh_inventory(request:Request):
    security.require(request,role='admin')
    return ssh_inventory.inventory()


@app.post('/api/ssh/groups')
def add_ssh_group(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        gid=ssh_inventory.create_group(payload)
    except ssh_inventory.InventoryError as exc:
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'ssh.group.create',gid,str(payload.get('name',''))[:80])
    return {'id':gid}


@app.put('/api/ssh/groups/{group_id}')
def edit_ssh_group(group_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        ssh_inventory.update_group(group_id,payload)
    except ssh_inventory.InventoryError as exc:
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'ssh.group.update',group_id,str(payload.get('name',''))[:80])
    return {'ok':True}


@app.delete('/api/ssh/groups/{group_id}')
def remove_ssh_group(group_id:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        ssh_inventory.delete_group(group_id)
    except ssh_inventory.InventoryError as exc:
        raise HTTPException(404,str(exc)) from None
    db.audit(user['username'],'ssh.group.delete',group_id,'Serveurs conservés')
    return {'ok':True}


@app.post('/api/ssh/servers')
def add_ssh_server(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        sid=ssh_inventory.create_server(payload)
    except ssh_inventory.InventoryError as exc:
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'ssh.server.create',sid,str(payload.get('fqdn',''))[:150])
    return {'id':sid}


@app.put('/api/ssh/servers/{server_id}')
def edit_ssh_server(server_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        ssh_inventory.update_server(server_id,payload)
    except ssh_inventory.InventoryError as exc:
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'ssh.server.update',server_id,'Configuration serveur')
    return {'ok':True}


@app.delete('/api/ssh/servers/{server_id}')
def remove_ssh_server(server_id:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    try:
        ssh_inventory.delete_server(server_id)
    except ssh_inventory.InventoryError as exc:
        raise HTTPException(409,str(exc)) from None
    db.audit(user['username'],'ssh.server.delete',server_id,'Entrée retirée de l’inventaire')
    return {'ok':True}


@app.get('/api/credentials')
def list_credentials(request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        items=con.execute('SELECT * FROM credentials ORDER BY name').fetchall()
    result=[]
    for row in items:
        values=security.decrypt(row['encrypted_payload'])
        result.append({'id':row['id'],'name':row['name'],'kind':row['kind'],
                       'created_at':row['created_at'],'updated_at':row['updated_at'],
                       'fields':list(values),'public':connections.public(values)})
    return {'items':result}


@app.post('/api/credentials')
def create_credential(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    name=str(payload.get('name','')).strip()
    fields=payload.get('payload',{})
    if not name or len(name)>120 or not isinstance(fields,dict) or len(json.dumps(fields))>30000:
        raise HTTPException(422,'Coffre invalide')
    kind=str(payload.get('kind','generic'))
    try:
        values=connections.normalize(kind,fields,is_new=True)
    except connections.ConnectionError as exc:
        raise HTTPException(422,str(exc)) from None
    with db.session() as con:
        try:
            cur=con.execute('INSERT INTO credentials (name,kind,encrypted_payload,created_at,updated_at) VALUES (?,?,?,?,?)',
                            (name,kind,security.encrypt(values),db.now(),db.now()))
        except db.sqlite3.IntegrityError:
            raise HTTPException(409,'Ce nom de coffre existe déjà')
        credential_id=cur.lastrowid
    db.audit(user['username'],'vault.create',credential_id,name)
    return {'id':credential_id}


@app.put('/api/credentials/{credential_id}')
def update_credential(credential_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    name=str(payload.get('name','')).strip()
    updates=payload.get('payload',{})
    if not name or len(name)>120 or not isinstance(updates,dict) or len(json.dumps(updates))>30000:
        raise HTTPException(422,'Champs du coffre invalides')
    with db.session() as con:
        row=con.execute('SELECT * FROM credentials WHERE id=?',(credential_id,)).fetchone()
        if not row: raise HTTPException(404,'Identifiant introuvable')
        kind=str(payload.get('kind') or row['kind'])
        if kind!=row['kind']:
            raise HTTPException(422,'Type de connexion non modifiable : cloner ou créer une nouvelle connexion')
        values=security.decrypt(row['encrypted_payload'])
        remove=payload.get('remove_fields',[])
        if not isinstance(remove,list):
            raise HTTPException(422,'Liste de champs à supprimer invalide')
        for key in remove:
            if key in connections.SECRET_KEYS: values.pop(key,None)
        try:
            values=connections.normalize(kind,updates,values,is_new=False)
        except connections.ConnectionError as exc:
            raise HTTPException(422,str(exc)) from None
        try:
            con.execute('UPDATE credentials SET name=?,kind=?,encrypted_payload=?,updated_at=? WHERE id=?',
                        (name,kind,security.encrypt(values),db.now(),credential_id))
        except db.sqlite3.IntegrityError:
            raise HTTPException(409,'Ce nom de coffre existe déjà')
    db.audit(user['username'],'vault.update',credential_id,name)
    return {'ok':True}


@app.post('/api/credentials/{credential_id}/test')
def test_credential(credential_id:int,request:Request,payload:dict[str,Any]|None=None):
    user=security.require(request,role='admin',mutate=True)
    params=payload or {}
    options=params.get('options',{})
    if (set(params)-{'options'} or not isinstance(options,dict) or
        len(json.dumps(options))>5000):
        raise HTTPException(422,'Options de diagnostic invalides')
    with db.session() as con:
        row=con.execute('SELECT kind,encrypted_payload FROM credentials WHERE id=?',(credential_id,)).fetchone()
    if not row: raise HTTPException(404,'Connexion introuvable')
    sending=options.get('send_email') is True or options.get('send_message') is True
    action='vault.test.send' if sending else 'vault.test'
    if sending:
        # Log the action before attempting network I/O; never log recipient or message body.
        db.audit(user['username'],'vault.test.send.attempt',credential_id,row['kind'])
    started=time.monotonic()
    try:
        values=security.decrypt(row['encrypted_payload'])
        if row['kind']=='ssh':
            # An SSH identity is reusable: test against a one-off FQDN without
            # persisting that host in the vault or server inventory.
            target_id=options.get('server_id')
            manual_host=options.get('manual_host')
            manual_port=options.get('manual_port')
            if target_id is not None and (manual_host is not None or manual_port is not None):
                raise connection_tests.ConnectionTestError('Choisir une cible SSH : inventaire ou FQDN manuel, pas les deux')
            if manual_host is not None or manual_port is not None:
                if not isinstance(manual_host,str):
                    raise connection_tests.ConnectionTestError('Saisir un FQDN SSH pour le test manuel')
                if manual_port is None:
                    manual_port=22
                if not isinstance(manual_port,(int,str)) or isinstance(manual_port,bool):
                    raise connection_tests.ConnectionTestError('Port SSH manuel invalide')
                values.update(host=ssh_inventory.fqdn(manual_host),port=ssh_inventory.port(manual_port))
            elif target_id is not None:
                target=ssh_inventory.server(target_id)
                values.update(host=target['fqdn'],port=target['port'])
            elif not values.get('host'):
                raise connection_tests.ConnectionTestError('Saisir un FQDN SSH ou choisir un serveur de l’inventaire')
            options={k:v for k,v in options.items()
                     if k not in ('server_id','manual_host','manual_port')}
        result=connection_tests.run(row['kind'],values,
                                    options=options,credential_id=credential_id)
    except ssh_inventory.InventoryError as exc:
        db.audit(user['username'],action+'.failed',credential_id,'ssh target')
        raise HTTPException(422,str(exc)) from None
    except connection_tests.ConnectionTestError as exc:
        db.audit(user['username'],action+'.failed',credential_id,row['kind'])
        raise HTTPException(422,str(exc)) from None
    except Exception as exc:
        db.audit(user['username'],action+'.failed',credential_id,row['kind'])
        # Never return raw exceptions, URLs with tokens, or decrypted credentials.
        raise HTTPException(422,'Test '+str(row['kind'])+' impossible ('+type(exc).__name__+')') from None
    db.audit(user['username'],action,credential_id,row['kind'])
    result['elapsed_ms']=round((time.monotonic()-started)*1000)
    return result


@app.post('/api/credentials/{credential_id}/clone')
def clone_credential(credential_id:int,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    name=str(payload.get('name','')).strip()
    if not name or len(name)>120: raise HTTPException(422,'Nom de copie invalide')
    with db.session() as con:
        row=con.execute('SELECT * FROM credentials WHERE id=?',(credential_id,)).fetchone()
        if not row: raise HTTPException(404,'Identifiant introuvable')
        try:
            cur=con.execute('INSERT INTO credentials (name,kind,encrypted_payload,created_at,updated_at) VALUES (?,?,?,?,?)',
                            (name,row['kind'],security.encrypt(security.decrypt(row['encrypted_payload'])),db.now(),db.now()))
        except db.sqlite3.IntegrityError:
            raise HTTPException(409,'Ce nom de coffre existe déjà')
        new_id=cur.lastrowid
    db.audit(user['username'],'vault.clone',new_id,'source #'+str(credential_id))
    return {'id':new_id}


@app.delete('/api/credentials/{credential_id}')
def delete_credential(credential_id:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    with db.session() as con:
        exists=con.execute('SELECT name FROM credentials WHERE id=?',(credential_id,)).fetchone()
        if not exists: raise HTTPException(404,'Coffre introuvable')
        if con.execute('SELECT 1 FROM datacenters WHERE credential_id=? LIMIT 1',(credential_id,)).fetchone():
            raise HTTPException(409,'Identifiant utilisé par un datacenter')
        jobs=con.execute('SELECT steps_json FROM jobs').fetchall()
        if any(str(step.get('config',{}).get(k,''))==str(credential_id)
               for row in jobs for step in json.loads(row['steps_json'])
               for k in ('credential_id','password_credential_id')):
            raise HTTPException(409,'Identifiant utilisé par un workflow')
        con.execute('DELETE FROM credentials WHERE id=?',(credential_id,))
    db.audit(user['username'],'vault.delete',credential_id,exists['name'])
    return {'ok':True}


@app.get('/api/users')
def list_users(request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        users=con.execute('SELECT id,username,display_name,source,role,groups_json,created_at,enabled,last_login_at FROM users ORDER BY username').fetchall()
        return {'items':[local_accounts.present(con,x) for x in users]}


@app.get('/api/admin/effective-permissions')
def effective_permissions(request:Request,user_id:int,q:str='',page:int=1,page_size:int=50):
    security.require(request,role='admin')
    if page<1 or page_size not in (15,50,100,200) or len(q)>150:
        raise HTTPException(422,'Filtres invalides')
    with db.session() as con:
        row=con.execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone()
        if not row: raise HTTPException(404,'Utilisateur introuvable')
        user=dict(row,groups_json=local_accounts.effective_groups(con,row))
        folder_acls={r['path']:r['acl_json'] for r in con.execute('SELECT path,acl_json FROM folder_permissions')}
        jobs=[db.obj(r,'acl_json') for r in con.execute('SELECT id,name,folder,acl_json FROM jobs ORDER BY folder,name,id')]
    counts={p:0 for p in security.JOB_PERMISSIONS}
    items=[]
    for job in jobs:
        rights=security.explain_permissions(user,job,folder_acls)
        for p in counts: counts[p]+=int(rights[p]['allowed'])
        if not q or q.casefold() in (job['name']+' '+job['folder']).casefold():
            items.append({'id':job['id'],'name':job['name'],'folder':job['folder'],'rights':rights})
    total=len(items)
    pages=max(1,(total+page_size-1)//page_size)
    page=min(page,pages)
    return {'user':{'id':user['id'],'username':user['username'],'role':user['role'],'enabled':bool(user['enabled']),'groups':user['groups_json']},'counts':counts,'total_jobs':len(jobs),'total':total,'page':page,'pages':pages,'items':items[(page-1)*page_size:page*page_size]}


@app.post('/api/users')
def create_local_user(payload:dict[str,Any],request:Request):
    actor=security.require(request,role='admin',mutate=True)
    try: return {'id':local_accounts.save_user(payload,actor)}
    except local_accounts.AccountError as exc: raise HTTPException(exc.status,str(exc)) from None


@app.put('/api/users/{user_id}')
def update_local_user(user_id:int,payload:dict[str,Any],request:Request):
    actor=security.require(request,role='admin',mutate=True)
    try: return {'id':local_accounts.save_user(payload,actor,user_id)}
    except local_accounts.AccountError as exc: raise HTTPException(exc.status,str(exc)) from None


@app.get('/api/local-groups')
def list_local_groups(request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        return {'items':local_accounts.group_list(con)}


@app.post('/api/local-groups')
def create_local_group(payload:dict[str,Any],request:Request):
    actor=security.require(request,role='admin',mutate=True)
    try: return {'id':local_accounts.save_group(payload,actor)}
    except local_accounts.AccountError as exc: raise HTTPException(exc.status,str(exc)) from None


@app.put('/api/local-groups/{group_id}')
def update_local_group(group_id:int,payload:dict[str,Any],request:Request):
    actor=security.require(request,role='admin',mutate=True)
    try: return {'id':local_accounts.save_group(payload,actor,group_id)}
    except local_accounts.AccountError as exc: raise HTTPException(exc.status,str(exc)) from None


@app.get('/api/audit')
def audit(request:Request, category:str='all', search:str=''):
    security.require(request,role='admin')
    prefixes={
        'all':(), 'pra':('pra.','dr.'),'agents':('agent.','agents.'),
        'jobs':('job.','run.','workflow.','execution.'),
        'security':('auth.','user.','ldap.','vault.'),
        'system':('update.','git.','system.','config.')
    }
    if category not in prefixes or len(search)>120:
        raise HTTPException(422,'Filtre d’audit invalide')
    where=[]; args=[]
    if category!='all':
        chunks=[]
        for prefix in prefixes[category]:
            chunks.append('action LIKE ?')
            args.append(prefix+'%')
        where.append('('+(' OR '.join(chunks))+')')
    if search.strip():
        where.append('(action LIKE ? OR actor LIKE ? OR target LIKE ? OR detail LIKE ?)')
        args.extend(['%'+search.strip()+'%']*4)
    sql='SELECT * FROM audit '+('WHERE '+' AND '.join(where) if where else '')
    sql+=' ORDER BY id DESC LIMIT 500'
    with db.session() as con:
        records=con.execute(sql,args).fetchall()
    return {'items':[dict(r) for r in records],'category':category}


def selected_update_branch(con):
    row=con.execute('SELECT branch FROM update_channel WHERE id=1').fetchone()
    return row['branch'] if row else (config.GIT_BRANCH if config.GIT_BRANCH in ('main','dev') else 'main')


@app.put('/api/updates/channel')
def update_channel(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    branch=payload.get('branch')
    if branch not in ('main','dev'):
        raise HTTPException(422,'Canal de mise à jour invalide')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute("SELECT 1 FROM updates WHERE status IN ('queued','running') LIMIT 1").fetchone():
            raise HTTPException(409,'Une opération Git est déjà en cours')
        con.execute('INSERT INTO update_channel(id,branch) VALUES (1,?) ON CONFLICT(id) DO UPDATE SET branch=excluded.branch',(branch,))
        con.execute("INSERT INTO updates(action,actor,created_at,status) VALUES ('check',?,?,'queued')",(user['username'],db.now()))
    db.audit(user['username'],'update.channel',branch)
    return {'git_branch':branch}


from . import backups, zabbix_hooks, backup_external, backup_sftp, backup_alerts


@app.get('/api/admin/zabbix')
def zabbix_list(request:Request):
    security.require(request,role='admin')
    return {'rules':zabbix_hooks.list_rules(),'events':zabbix_hooks.events()}


@app.post('/api/admin/zabbix')
@app.put('/api/admin/zabbix/{rule_id}')
def zabbix_save(payload:dict[str,Any],request:Request,rule_id:int|None=None):
    user=security.require(request,role='admin',mutate=True)
    try: result=zabbix_hooks.save(payload,rule_id)
    except zabbix_hooks.HookError as exc: raise HTTPException(exc.status,str(exc)) from None
    db.audit(user['username'],'zabbix.rule.save',result['id'])
    return result


@app.post('/api/admin/zabbix/{rule_id}/rotate')
def zabbix_rotate(rule_id:int,request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: token=zabbix_hooks.rotate(rule_id)
    except zabbix_hooks.HookError as exc: raise HTTPException(exc.status,str(exc)) from None
    db.audit(user['username'],'zabbix.token.rotate',rule_id)
    return {'token':token}


@app.post('/api/hooks/zabbix/{rule_id}')
async def zabbix_receive(rule_id:int,request:Request):
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>4096: raise HTTPException(413,'Événement trop volumineux')
    try: payload=json.loads(raw)
    except (ValueError,UnicodeError): raise HTTPException(422,'JSON invalide') from None
    if not isinstance(payload,dict): raise HTTPException(422,'JSON invalide')
    from starlette.concurrency import run_in_threadpool
    try: result=await run_in_threadpool(zabbix_hooks.receive,rule_id,request.headers.get('X-Origami-Zabbix-Token',''),payload)
    except zabbix_hooks.HookError as exc: raise HTTPException(exc.status,str(exc)) from None
    return result



@app.get('/api/admin/backups')
def list_backups(request:Request):
    security.require(request,role='admin')
    return {'items':backups.list_backups(),'max_database_bytes':backups.MAX_BYTES,'schedule':backups.settings(),'events':backups.events(),'restore_supported':backups.restore_supported(),'restore_status':backups.restore_status(),'external':backup_external.settings(),'sftp':backup_sftp.settings(),'alerts':backup_alerts.settings(),'storage':backups.storage()}


@app.put('/api/admin/backups/alerts')
def backup_alert_settings(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: result=backup_alerts.save(payload)
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'backup.alert.settings','matrix')
    return result


@app.delete('/api/admin/backups/{name}')
def delete_backup(name:str,request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: backups.delete(name)
    except FileNotFoundError: raise HTTPException(404,'Archive introuvable') from None
    except ValueError as exc: raise HTTPException(409,str(exc)) from None
    db.audit(user['username'],'backup.delete',name)
    return {'ok':True}


@app.put('/api/admin/backups/sftp')
def backup_sftp_settings(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: result=backup_sftp.save(payload)
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'backup.sftp.settings','sftp')
    return result


@app.post('/api/admin/backups/{name}/sftp')
def backup_sftp_copy(name:str,request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: backup_sftp.enqueue(name,force=True)
    except FileNotFoundError: raise HTTPException(404,'Archive introuvable') from None
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'backup.sftp.copy',name)
    return {'status':'queued'}


@app.put('/api/admin/backups/external')
def backup_external_settings(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: result=backup_external.save(payload.get('enabled'))
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'backup.external.settings','nfs',str(result['enabled']))
    return result


@app.post('/api/admin/backups/{name}/copy')
def backup_external_copy(name:str,request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: backup_external.enqueue(name,force=True)
    except FileNotFoundError: raise HTTPException(404,'Archive introuvable') from None
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'backup.external.copy',name)
    return {'status':'queued'}


@app.put('/api/admin/backups/schedule')
def configure_backup_schedule(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: result=backups.save_settings(payload)
    except ValueError as exc: raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'backup.schedule','schedule',str(payload))
    return result


@app.post('/api/admin/backups')
def create_backup(request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: name=backups.create()
    except ValueError as exc:
        backups.record_event('manual','failed',message=str(exc))
        raise HTTPException(409,str(exc)) from None
    except Exception:
        backups.record_event('manual','failed',message='Sauvegarde impossible')
        raise HTTPException(500,'Sauvegarde impossible ; vérifier le stockage et la clé') from None
    backups.record_event('manual','success',name,'Sauvegarde chiffrée créée')
    backup_external.enqueue(name)
    backup_sftp.enqueue(name)
    db.audit(user['username'],'backup.create',name)
    return {'name':name}


@app.post('/api/admin/backups/import')
async def import_backup(request:Request):
    user=security.require(request,role='admin',mutate=True)
    import tempfile
    from starlette.concurrency import run_in_threadpool
    if request.headers.get('content-type','').split(';')[0]!='application/octet-stream':
        raise HTTPException(415,'Fichier chiffré attendu')
    with tempfile.TemporaryDirectory(prefix='import-',dir=backups.directory()) as tmp:
        path=Path(tmp)/'archive.fernet'
        size=0
        with path.open('xb') as stream:
            async for chunk in request.stream():
                size+=len(chunk)
                if size>backups.MAX_BYTES*2:
                    raise HTTPException(413,'Archive trop volumineuse')
                stream.write(chunk)
        try: result=await run_in_threadpool(backups.import_archive,path)
        except ValueError as exc:
            db.audit(user['username'],'backup.import.failed','archive',str(exc))
            raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'backup.import',result['name'])
    return result


@app.post('/api/admin/backups/{name}/restore')
def restore_backup(name:str,payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    if payload.get('confirmation')!='RESTAURER':
        raise HTTPException(422,'Confirmation RESTAURER requise')
    with db.session() as con:
        if con.execute("SELECT 1 FROM runs WHERE status IN ('running','cancelling','queued') LIMIT 1").fetchone():
            raise HTTPException(409,'Des exécutions sont actives ou en attente')
        if con.execute("SELECT 1 FROM updates WHERE status IN ('running','queued') LIMIT 1").fetchone():
            raise HTTPException(409,'Une mise à jour est en cours')
    try: result=backups.request_restore(name,user['username'])
    except FileNotFoundError: raise HTTPException(404,'Sauvegarde introuvable') from None
    except ValueError as exc: raise HTTPException(409,str(exc)) from None
    db.audit(user['username'],'backup.restore.request',name)
    return result


@app.post('/api/admin/backups/{name}/verify')
def verify_backup(name:str,request:Request):
    user=security.require(request,role='admin',mutate=True)
    try: result=backups.verify(name)
    except FileNotFoundError: raise HTTPException(404,'Sauvegarde introuvable') from None
    except ValueError as exc:
        db.audit(user['username'],'backup.verify.failed',name[:100],str(exc))
        raise HTTPException(422,str(exc)) from None
    db.audit(user['username'],'backup.verify',name,'Intégrité et chiffrement validés')
    return result


@app.get('/api/admin/backups/{name}')
def download_backup(name:str,request:Request):
    user=security.require(request,role='admin')
    try: path=backups.path_for(name)
    except (ValueError,FileNotFoundError): raise HTTPException(404,'Sauvegarde introuvable') from None
    db.audit(user['username'],'backup.download',name)
    return FileResponse(path,filename=name,media_type='application/octet-stream',
                        headers={'Cache-Control':'no-store'})


@app.get('/api/updates')
def updates(request:Request):
    security.require(request,role='admin')
    with db.session() as con:
        rows=con.execute('SELECT * FROM updates ORDER BY id DESC LIMIT 15').fetchall()
        branch=selected_update_branch(con)
    state=config.DATA/'update-state.json'
    info={}
    if state.exists():
        try: info=json.loads(state.read_text())
        except (OSError,ValueError): pass
    heartbeat_path=config.DATA/'update-worker-heartbeat.json'
    worker_online=False
    if heartbeat_path.is_file():
        try:
            worker_online=0<=time.time()-heartbeat_path.stat().st_mtime<25
        except OSError:
            pass
    return {'version':config.APP_VERSION,'git_branch':branch,
            'worker':info,'worker_online':worker_online,
            'requests':[dict(x) for x in rows]}


@app.post('/api/updates/request')
def request_update(payload:dict[str,Any],request:Request):
    user=security.require(request,role='admin',mutate=True)
    action=payload.get('action')
    if action not in ('check','preflight','apply'):
        raise HTTPException(422,'Action inconnue')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        queued=con.execute("SELECT COUNT(*) FROM updates WHERE status IN ('queued','running')").fetchone()[0]
        if queued: raise HTTPException(409,'Une opération Git est déjà en cours')
        cur=con.execute('INSERT INTO updates (action,actor,created_at,status) VALUES (?,?,?,?)',
                        (action,user['username'],db.now(),'queued'))
    db.audit(user['username'],'update.'+action,cur.lastrowid)
    return {'request_id':cur.lastrowid}
