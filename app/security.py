"""Authentication, session/CSRF, LDAP over TLS and encrypted credential vault."""
import hashlib
import hmac
import json
import re
import secrets
import ssl
from datetime import datetime, timezone, timedelta
from cryptography.fernet import Fernet
from argon2 import PasswordHasher, exceptions as argon_exceptions
from fastapi import HTTPException, Request
from . import config, db, ldap_settings, local_accounts

ph = PasswordHasher()


def sha(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def cipher():
    if not config.VAULT_KEY:
        raise RuntimeError('VAULT_KEY non défini : lancez ops/bootstrap.sh')
    return Fernet(config.VAULT_KEY.encode())


def encrypt(data):
    return cipher().encrypt(json.dumps(data, ensure_ascii=False).encode()).decode()


def decrypt(blob):
    return json.loads(cipher().decrypt(blob.encode()))


def initialize_admin():
    if not config.ADMIN_PASSWORD:
        with db.session() as con:
            n = con.execute('SELECT COUNT(*) FROM users').fetchone()[0]
        if not n:
            raise RuntimeError('ADMIN_PASSWORD manquant pour créer le premier administrateur')
        return
    with db.session() as con:
        existing = con.execute('SELECT id FROM users WHERE username=?', ('admin',)).fetchone()
        if not existing:
            if len(config.ADMIN_PASSWORD) < 12:
                raise RuntimeError('ADMIN_PASSWORD doit faire au moins 12 caractères')
            con.execute('INSERT INTO users (username,display_name,password_hash,source,role,groups_json,created_at) VALUES (?,?,?,?,?,?,?)',
                        ('admin', 'Administrateur local', ph.hash(config.ADMIN_PASSWORD), 'local', 'admin', '["admins"]', db.now()))


def ldap_authenticate(username, password):
    """LDAP users must bind successfully; directory group DNs map to job ACL and roles."""
    settings=ldap_settings.current()
    if not settings['enabled'] or not settings['uri']:
        return None
    if not (settings['uri'].startswith('ldaps://') or settings['starttls']):
        raise RuntimeError('LDAP refuse toute liaison en clair : LDAPS ou STARTTLS requis')
    try:
        from ldap3 import Server, Connection, SUBTREE, Tls, NONE
        from ldap3.utils.conv import escape_filter_chars
        from ldap3.core.exceptions import LDAPException
        uri = settings['uri']
        tls = ldap_settings.tls_for(settings)
        server = Server(uri, tls=tls, connect_timeout=8, get_info=NONE)
        svc = Connection(server, user=settings['bind_dn'], password=settings['bind_password'],
                         auto_bind=not settings['starttls'], receive_timeout=8, check_names=False)
        if settings['starttls']:
            svc.open()
            if not svc.start_tls() or not svc.bind():
                return None
        attr = settings['user_attribute']
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9-]*', attr):
            raise RuntimeError('LDAP_USER_ATTRIBUTE non valide')
        query = f'(&(objectClass=person)({attr}={escape_filter_chars(username)}))'
        svc.search(settings['base_dn'], query, SUBTREE, attributes=['cn', 'displayName', 'memberOf'])
        if len(svc.entries) != 1:
            svc.unbind()
            return None
        entry = svc.entries[0]
        user_dn = entry.entry_dn
        groups = [str(g) for g in entry.memberOf.values] if 'memberOf' in entry else []
        display_name = str(entry.displayName.value or username) if 'displayName' in entry else username
        # OpenLDAP posixGroup/memberUid and groupOfNames/member often lack memberOf.
        # Resolve them through the configured group subtree before unbinding the service.
        if settings['group_base_dn']:
            safe_uid=escape_filter_chars(username)
            safe_dn=escape_filter_chars(user_dn)
            membership=f'(|(memberUid={safe_uid})(member={safe_dn})(uniqueMember={safe_dn}))'
            svc.search(settings['group_base_dn'],membership,SUBTREE,attributes=['cn'],size_limit=300)
            groups.extend(item.entry_dn for item in svc.entries)
        if settings['nested_groups']:
            # AD LDAP_MATCHING_RULE_IN_CHAIN: nested group memberships for user DN.
            svc.search(settings['group_base_dn'], f'(&(objectClass=group)(member:1.2.840.113556.1.4.1941:={escape_filter_chars(user_dn)}))', SUBTREE, attributes=['distinguishedName'])
            groups.extend(x.entry_dn for x in svc.entries)
        svc.unbind()
        user_conn = Connection(server, user=user_dn, password=password, auto_bind=not settings['starttls'], receive_timeout=8, check_names=False)
        if settings['starttls']:
            user_conn.open()
            if not user_conn.start_tls() or not user_conn.bind():
                return None
        user_conn.unbind()
        names = sorted({m.group(1).lower() for dn in groups if (m := re.search(r'CN=([^,]+)', dn, re.I))})
        if settings['admin_group'].lower() in names:
            role = 'admin'
        elif settings['operator_group'].lower() in names:
            role = 'operator'
        elif settings['viewer_group'].lower() in names:
            role = 'viewer'
        else:
            return None  # refuse directory users with no mapped application group
        return {'username': username.lower(), 'display_name': display_name, 'role': role, 'groups': names}
    except (OSError, ConnectionError, LDAPException):
        return None


def authenticate(username, password):
    username = username.strip().lower()
    if not username or not password:
        return None
    with db.session() as con:
        local = con.execute("SELECT * FROM users WHERE username=? AND source='local'", (username,)).fetchone()
    if local:
        if not local['enabled'] or not local['password_hash']:
            return None
        try:
            ph.verify(local['password_hash'], password)
            with db.session() as con:
                current=con.execute('SELECT * FROM users WHERE id=? AND enabled=1 AND password_hash=?',(local['id'],local['password_hash'])).fetchone()
                if not current: return None
                result=dict(current,groups_json=local_accounts.effective_groups(con,current))
            return result
        except (argon_exceptions.VerifyMismatchError, argon_exceptions.VerificationError):
            return None
    info = ldap_authenticate(username, password)
    if not info:
        return None
    with db.session() as con:
        con.execute('INSERT INTO users (username,display_name,password_hash,source,role,groups_json,created_at) VALUES (?,?,?,?,?,?,?) '
                    'ON CONFLICT(username) DO UPDATE SET display_name=excluded.display_name,role=excluded.role,groups_json=excluded.groups_json WHERE users.source=\'ldap\'',
                    (info['username'], info['display_name'], None, 'ldap', info['role'], json.dumps([g for g in info['groups'] if not g.casefold().startswith(local_accounts.PREFIX)]), db.now()))
        row = con.execute("SELECT * FROM users WHERE username=? AND source='ldap' AND enabled=1", (info['username'],)).fetchone()
        return dict(row,groups_json=local_accounts.effective_groups(con,row)) if row else None


def create_session(user,auth_method='standard',sso_revision=None):
    sid, csrf = secrets.token_urlsafe(40), secrets.token_urlsafe(32)
    expire = (datetime.now(timezone.utc) + timedelta(hours=config.SESSION_HOURS)).isoformat(timespec='seconds')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if auth_method=='sso':
            from . import sso
            cfg,revision=sso.read_config(con)
            if not cfg['enabled'] or revision!=sso_revision:
                raise HTTPException(401,'Configuration SSO modifiée')
        current=con.execute('SELECT enabled,password_hash,role,groups_json FROM users WHERE id=?',(user['id'],)).fetchone()
        if not current or not current['enabled'] or current['password_hash']!=user.get('password_hash'):
            raise HTTPException(401,'Compte modifié : reconnectez-vous')
        if auth_method=='sso' and (current['role']!=user['role'] or set(local_accounts.effective_groups(con,dict(current,id=user['id'])))!=set(user['groups_json'])):
            raise HTTPException(401,'Droits modifiés : reconnectez-vous')
        con.execute('DELETE FROM sessions WHERE expires_at<?', (db.now(),))
        con.execute('INSERT INTO sessions (sid_hash,user_id,csrf_hash,expires_at,auth_method) VALUES (?,?,?,?,?)',
                    (sha(sid), user['id'], sha(csrf), expire,auth_method))
        con.execute('UPDATE users SET last_login_at=? WHERE id=?',(db.now(),user['id']))
    return sid, csrf


def get_user(request: Request, mutate=False):
    sid = request.cookies.get('origami_session', '')
    if not sid:
        raise HTTPException(401, 'Connexion requise')
    with db.session() as con:
        user = con.execute('SELECT users.*,sessions.csrf_hash FROM sessions JOIN users ON users.id=sessions.user_id '
                           'WHERE sid_hash=? AND expires_at>? AND users.enabled=1', (sha(sid), db.now())).fetchone()
        if not user:
            raise HTTPException(401, 'Session expirée')
        result = dict(user,groups_json=local_accounts.effective_groups(con,user))
    if mutate:
        csrf = request.headers.get('X-CSRF-Token', '')
        if not csrf or not hmac.compare_digest(sha(csrf), result['csrf_hash']):
            raise HTTPException(403, 'Jeton CSRF manquant ou invalide')
    result.pop('password_hash', None)
    result.pop('csrf_hash', None)
    return result


def require(request, role=None, mutate=False):
    u = get_user(request, mutate)
    roles = {'viewer': 1, 'operator': 2, 'admin': 3}
    if role and roles.get(u['role'], 0) < roles.get(role, 99):
        raise HTTPException(403, 'Droits insuffisants')
    return u


JOB_PERMISSIONS=('view','run','edit','logs','cancel')


def effective_acl(acl):
    if isinstance(acl,str):
        acl=json.loads(acl)
    acl=acl or {}
    result={k:list(acl.get(k,[])) for k in ('view','run','edit','user_view','user_run','user_edit')}
    # Preserve legacy implied access until an administrator explicitly saves
    # the separate permissions. An explicit empty list means no grant.
    for prefix in ('','user_'):
        for action,legacy in (('logs',('view','run','edit')),('cancel',('run','edit'))):
            key=prefix+action
            result[key]=list(acl[key]) if key in acl else (list(dict.fromkeys(v for k in legacy for v in result[k])) if not prefix else [])
    return result


def inherited_acl(job, folder_acls=None):
    acl=effective_acl(job.get('acl_json'))
    folder=job.get('folder')
    if not folder:
        return acl
    from . import db
    parts=folder.split('/')
    paths=['/'.join(parts[:i]) for i in range(1,len(parts)+1)]
    if folder_acls is None:
        with db.session() as con:
            folder_acls={r['path']:r['acl_json'] for r in con.execute('SELECT path,acl_json FROM folder_permissions WHERE path IN ('+','.join('?' for _ in paths)+')',paths)}
    for path in paths:
        inherited=effective_acl(folder_acls.get(path,{}))
        for key in acl:
            acl[key]=list(dict.fromkeys(acl[key]+inherited[key]))
    return acl


def can_job(user, job, action='view', folder_acls=None):
    if user['role']=='admin':
        return True
    if action not in JOB_PERMISSIONS or user['role'] not in ('viewer','operator'):
        return False
    if action in ('run','edit','cancel') and user['role']!='operator':
        return False
    acl=inherited_acl(job,folder_acls)
    groups={g.lower() for g in user.get('groups_json',[])}
    uid=str(user.get('id',''))
    def granted(perm):
        return bool(groups.intersection(g.lower() for g in acl[perm])) or (bool(uid) and uid in acl['user_'+perm])
    if action=='view':
        return any(granted(p) for p in JOB_PERMISSIONS)
    if action=='run':
        return granted('run') or granted('edit')
    return granted(action)


def job_permissions(user, job, folder_acls=None):
    if folder_acls is None and user['role']!='admin' and job.get('folder'):
        with db.session() as con:
            folder_acls={r['path']:r['acl_json'] for r in con.execute('SELECT path,acl_json FROM folder_permissions')}
    return {action:can_job(user,job,action,folder_acls) for action in JOB_PERMISSIONS}


def explain_permissions(user,job,folder_acls):
    """Use the authorization evaluator, including role restrictions and implied grants."""
    result=job_permissions(user,job,folder_acls)
    if not user.get('enabled',True):
        return {p:{'allowed':False,'sources':[],'reason':'Compte désactivé'} for p in JOB_PERMISSIONS}
    if user['role']=='admin':
        return {p:{'allowed':True,'sources':[{'type':'role','name':'Administrateur global'}],'reason':''} for p in JOB_PERMISSIONS}
    groups={g.casefold() for g in user.get('groups_json',[])}
    uid=str(user.get('id',''))
    sources=[('workflow',job['name'],job.get('acl_json'))]
    parts=job.get('folder','').split('/')
    for i in range(1,len(parts)+1):
        path='/'.join(parts[:i])
        if path in folder_acls: sources.append(('folder',path,folder_acls[path]))
    out={}
    for action,allowed in result.items():
        matches=[]
        if allowed:
            rights=JOB_PERMISSIONS if action=='view' else ('run','edit') if action=='run' else (action,)
            for kind,name,raw in sources:
                acl=effective_acl(raw)
                for perm in rights:
                    matches.extend({'type':kind,'name':name,'grant':perm,'principal':g,'principal_type':'group'} for g in acl[perm] if g.casefold() in groups)
                    if uid and uid in acl['user_'+perm]:
                        matches.append({'type':kind,'name':name,'grant':perm,'principal':uid,'principal_type':'user'})
        out[action]={'allowed':allowed,'sources':matches,'reason':'' if allowed else ('Rôle global insuffisant' if action in ('run','edit','cancel') and user['role']!='operator' else 'Aucune autorisation')}
    return out


def present_user(user):
    return {'id': user['id'], 'username': user['username'], 'display_name': user['display_name'],
            'role': user['role'], 'groups': user.get('groups_json', []), 'source': user['source']}
