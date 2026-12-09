"""OIDC confidential client with authorization code + PKCE, one-use browser-bound state."""
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
import ssl
import logging
from urllib.parse import urlencode, urlsplit

import httpx
import jwt

from . import config, db, security, local_accounts


class SSOError(ValueError):
    pass


logger=logging.getLogger('uvicorn.error')


def diagnostic(exc):
    # Never include arbitrary exception text, URLs, response bodies, codes or tokens.
    if isinstance(exc, SSOError):
        return str(exc)  # SSOError messages in this module are fixed strings.
    if isinstance(exc, jwt.ExpiredSignatureError): return 'ID Token expiré'
    if isinstance(exc, jwt.InvalidAudienceError): return 'Audience de l’ID Token incorrecte'
    if isinstance(exc, jwt.InvalidIssuerError): return 'Issuer de l’ID Token incorrect'
    if isinstance(exc, jwt.MissingRequiredClaimError): return 'Claim obligatoire absent de l’ID Token'
    if isinstance(exc, jwt.InvalidSignatureError): return 'Signature de l’ID Token invalide'
    if isinstance(exc, jwt.PyJWTError): return 'ID Token invalide'
    if isinstance(exc, httpx.HTTPStatusError): return 'Réponse HTTP '+str(exc.response.status_code)+' du fournisseur OIDC'
    if isinstance(exc, httpx.TimeoutException): return 'Délai de connexion au fournisseur OIDC dépassé'
    if isinstance(exc, httpx.ConnectError):
        cause=exc
        for _ in range(8):
            if isinstance(cause,ssl.SSLError): return 'Validation TLS du fournisseur OIDC en échec'
            cause=cause.__cause__
            if cause is None: break
        return 'Connexion au fournisseur OIDC impossible (DNS, réseau ou TLS)'
    if isinstance(exc, httpx.HTTPError): return 'Erreur de transport HTTP OIDC'
    return 'Erreur interne ou réponse OIDC invalide ('+type(exc).__name__+')'


def report(stage,exc):
    message=stage+' : '+diagnostic(exc)
    logger.warning('SSO : %s',message)
    return message


DEFAULTS=dict(enabled=False,issuer='',base_url='',client_id='',client_secret='',
              groups_claim='groups',admin_group='',operator_group='',viewer_group='',
              link_ldap=False)


def read_config(con):
    row=con.execute('SELECT encrypted_config FROM sso_settings WHERE id=1').fetchone()
    if not row:
        return dict(DEFAULTS),''
    return dict(DEFAULTS,**security.decrypt(row['encrypted_config'])),security.sha(row['encrypted_config'])


def current():
    with db.session() as con:
        return read_config(con)


def public():
    cfg,_=current()
    for key in GROUP_FIELDS:
        cfg[key]=group_values(cfg[key])
    secret=cfg.pop('client_secret')
    return dict(cfg,has_client_secret=bool(secret),redirect_uri=cfg['base_url']+'/api/auth/sso/callback' if cfg['base_url'] else '')


def https_url(value,origin_only=False):
    if not isinstance(value,str) or not value or len(value)>2000 or any(c.isspace() or c=='\\' for c in value):
        raise SSOError('URL HTTPS invalide')
    try:
        p=urlsplit(value)
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.query or p.fragment or (origin_only and p.path not in ('','/')):
            raise ValueError()
        if p.port is not None and not 1<=p.port<=65535:
            raise ValueError()
    except ValueError:
        raise SSOError('URL HTTPS invalide (sans paramètres ni identifiants)') from None
    return value.rstrip('/')


def origin(url):
    p=urlsplit(url)
    return (p.scheme,p.hostname,p.port or 443)


GROUP_FIELDS = ('admin_group','operator_group','viewer_group')


def group_values(value):
    # Legacy settings are a single literal group; new settings are arrays.
    items = [value] if isinstance(value,str) else value
    if not isinstance(items,list) or len(items)>1000:
        raise SSOError('Liste de groupes SSO invalide')
    result=[]
    for item in items:
        if not isinstance(item,str):
            raise SSOError('Groupe SSO invalide')
        item=item.strip().lower()
        if not item:
            continue
        if item.startswith('local:') or len(item)>120 or any(ord(c)<32 or ord(c)==127 for c in item):
            raise SSOError('Groupe SSO invalide')
        if item not in result:
            result.append(item)
    return result


def group_role(cfg,groups):
    return next((r for r in ('admin','operator','viewer')
                 if set(group_values(cfg[r+'_group'])).intersection(groups)),None)


def validate(cfg):
    if type(cfg['enabled']) is not bool or type(cfg['link_ldap']) is not bool:
        raise SSOError('Option SSO invalide')
    for key in DEFAULTS:
        if key not in ('enabled','link_ldap',*GROUP_FIELDS) and (not isinstance(cfg[key],str) or len(cfg[key])>2000):
            raise SSOError('Champ SSO invalide')
    if cfg['issuer']: cfg['issuer']=https_url(cfg['issuer'])
    if cfg['base_url']: cfg['base_url']=https_url(cfg['base_url'],True)
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',cfg['groups_claim']):
        raise SSOError('Nom du claim de groupes invalide')
    for k in GROUP_FIELDS:
        cfg[k]=group_values(cfg[k])
    if cfg['enabled']:
        if not config.COOKIE_SECURE:
            raise SSOError('COOKIE_SECURE=true et HTTPS sont requis pour activer le SSO')
        if not all(cfg[k] for k in ('issuer','base_url','client_id','client_secret')):
            raise SSOError('Issuer, URL OrigamiTasks, client ID et secret obligatoires')
        if not any(cfg[k] for k in ('admin_group','operator_group','viewer_group')):
            raise SSOError('Au moins un groupe autorisé est obligatoire')
    return cfg


def save(payload,actor):
    if set(payload)-set(DEFAULTS):
        raise SSOError('Paramètres SSO inconnus')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        cfg,_=read_config(con)
        values=dict(payload)
        if values.get('client_secret')=='': values.pop('client_secret')
        cfg=validate(dict(cfg,**values))
        con.execute('INSERT INTO sso_settings(id,encrypted_config,updated_at) VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET encrypted_config=excluded.encrypted_config,updated_at=excluded.updated_at',
                    (security.encrypt(cfg),db.now()))
        con.execute('DELETE FROM sso_pending')
        con.execute("DELETE FROM sessions WHERE auth_method='sso'")
        con.execute('INSERT INTO audit(actor,action,target,detail,created_at) VALUES (?,?,?,?,?)',
                    (actor,'auth.sso.settings','sso','Configuration modifiée ; sessions SSO révoquées',db.now()))


def http_client():
    return httpx.Client(timeout=10,follow_redirects=False,trust_env=False)


def json_response(response):
    response.raise_for_status()
    if len(response.content)>1024*1024: raise SSOError('Réponse OIDC trop volumineuse')
    value=response.json()
    if not isinstance(value,dict): raise SSOError('Réponse OIDC invalide')
    return value


def discover(cfg,client):
    issuer=cfg['issuer']
    doc=json_response(client.get(issuer+'/.well-known/openid-configuration'))
    if doc.get('issuer')!=issuer: raise SSOError('Issuer OIDC différent de la configuration')
    for key in ('authorization_endpoint','token_endpoint','jwks_uri'):
        endpoint=https_url(doc.get(key))
        if origin(endpoint)!=origin(issuer): raise SSOError('Endpoints OIDC hors origine de confiance')
        doc[key]=endpoint
    if 'RS256' not in doc.get('id_token_signing_alg_values_supported',[]):
        raise SSOError('Signature RS256 requise')
    return doc


def safe_next(value):
    return value if isinstance(value,str) and re.fullmatch(r'#/(runs|jobs)/[1-9]\d{0,14}',value) else ''


def begin(next_route=''):
    cfg,rev=current()
    if not cfg['enabled'] or not config.COOKIE_SECURE: raise SSOError('SSO désactivé ou HTTPS non configuré')
    with http_client() as client:
        doc=discover(cfg,client)
    state,browser,nonce,verifier=(secrets.token_urlsafe(32) for _ in range(4))
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    flow=dict(nonce=nonce,verifier=verifier,revision=rev,next=safe_next(next_route))
    now=int(time.time())
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if read_config(con)[1]!=rev: raise SSOError('Configuration modifiée')
        con.execute('DELETE FROM sso_pending WHERE expires_at<=?',(now,))
        if con.execute('SELECT COUNT(*) FROM sso_pending').fetchone()[0]>=1000:
            raise SSOError('Trop de demandes SSO en cours')
        con.execute('INSERT INTO sso_pending VALUES (?,?,?,?)',(security.sha(state),security.sha(browser),security.encrypt(flow),now+300))
    params=dict(client_id=cfg['client_id'],redirect_uri=cfg['base_url']+'/api/auth/sso/callback',
                response_type='code',scope='openid profile',state=state,nonce=nonce,
                code_challenge=challenge,code_challenge_method='S256')
    return doc['authorization_endpoint']+'?'+urlencode(params),browser


def consume(state,browser):
    if not state or not browser or len(state)>200 or len(browser)>200:
        raise SSOError('Session SSO invalide')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        row=con.execute('SELECT * FROM sso_pending WHERE state_hash=?',(security.sha(state),)).fetchone()
        if not row or row['expires_at']<=int(time.time()) or not hmac.compare_digest(row['browser_hash'],security.sha(browser)):
            raise SSOError('Session SSO invalide ou expirée')
        con.execute('DELETE FROM sso_pending WHERE state_hash=?',(security.sha(state),))
        flow=security.decrypt(row['encrypted_flow'])
    return flow


def verify_token(token,cfg,doc,flow,client):
    if not isinstance(token,str) or len(token)>100000: raise SSOError('ID token invalide')
    header=jwt.get_unverified_header(token)
    kid=header.get('kid')
    if header.get('alg')!='RS256' or not isinstance(kid,str) or not kid: raise SSOError('Signature OIDC invalide')
    jwks=json_response(client.get(doc['jwks_uri']))
    keys=[key for key in jwks.get('keys',[]) if isinstance(key,dict) and key.get('kid')==kid and key.get('kty')=='RSA' and key.get('use','sig')=='sig' and key.get('alg','RS256')=='RS256']
    if len(keys)!=1: raise SSOError('Clé de signature inconnue')
    key=jwt.PyJWK.from_dict(keys[0],algorithm='RS256').key
    if key.key_size<2048: raise SSOError('Clé RSA trop courte')
    claims=jwt.decode(token,key,algorithms=['RS256'],audience=cfg['client_id'],issuer=cfg['issuer'],
                      options={'require':['iss','sub','aud','exp','iat','nonce']},leeway=30)
    aud=claims['aud']
    if (isinstance(aud,list) and len(aud)>1 and claims.get('azp')!=cfg['client_id']) or ('azp' in claims and claims['azp']!=cfg['client_id']):
        raise SSOError('Client autorisé invalide')
    if not isinstance(claims['nonce'],str) or not hmac.compare_digest(claims['nonce'],flow['nonce']):
        raise SSOError('Nonce invalide')
    return claims


def provision(cfg,rev,claims):
    username=claims.get('preferred_username')
    subject=claims.get('sub')
    if not isinstance(username,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]{0,119}',username) or not isinstance(subject,str) or not 1<=len(subject)<=255:
        raise SSOError('Identité OIDC invalide')
    username=username.lower()
    raw=claims.get(cfg['groups_claim'])
    if not isinstance(raw,list) or len(raw)>1000 or any(not isinstance(x,str) or len(x)>120 for x in raw):
        raise SSOError('Claim de groupes absent ou invalide')
    groups=sorted({x.lower() for x in raw if x and not x.lower().startswith('local:')})
    role=group_role(cfg,groups)
    if not role: raise SSOError('Aucun groupe SSO autorisé')
    display=claims.get('name')
    display=display[:120] if isinstance(display,str) and display.strip() else username
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if read_config(con)[1]!=rev: raise SSOError('Configuration SSO modifiée')
        linked=con.execute('SELECT user_id FROM sso_identities WHERE issuer=? AND subject=?',(cfg['issuer'],subject)).fetchone()
        if linked:
            row=con.execute('SELECT * FROM users WHERE id=?',(linked['user_id'],)).fetchone()
            if not row or row['username']!=username or row['source']=='local' or not row['enabled']:
                raise SSOError('Compte associé invalide ou désactivé')
            if row['source']=='ldap' and not cfg['link_ldap']: raise SSOError('Association LDAP désactivée')
            uid=row['id']
        else:
            row=con.execute('SELECT * FROM users WHERE lower(username)=?',(username,)).fetchone()
            if row:
                if row['source']!='ldap' or not cfg['link_ldap'] or not row['enabled'] or row['username']!=username:
                    raise SSOError('Identifiant déjà utilisé')
                uid=row['id']
                if con.execute('SELECT 1 FROM sso_identities WHERE user_id=?',(uid,)).fetchone(): raise SSOError('Compte déjà associé')
            else:
                uid=con.execute('INSERT INTO users(username,display_name,source,role,groups_json,created_at) VALUES (?,?,?,?,?,?)',
                                (username,display,'sso',role,json.dumps(groups),db.now())).lastrowid
            con.execute('INSERT INTO sso_identities(issuer,subject,user_id) VALUES (?,?,?)',(cfg['issuer'],subject,uid))
        old=con.execute('SELECT role,groups_json FROM users WHERE id=?',(uid,)).fetchone()
        if old['role']!=role or set(json.loads(old['groups_json']))!=set(groups):
            con.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
        con.execute('UPDATE users SET display_name=?,role=?,groups_json=? WHERE id=?',(display,role,json.dumps(groups),uid))
        row=con.execute('SELECT * FROM users WHERE id=?',(uid,)).fetchone()
        return dict(row,groups_json=local_accounts.effective_groups(con,row))


def finish(code,state,browser):
    flow=consume(state,browser)
    cfg,rev=current()
    if not cfg['enabled'] or not config.COOKIE_SECURE or rev!=flow['revision'] or not code or len(code)>4000:
        raise SSOError('Session SSO invalide')
    with http_client() as client:
        try: doc=discover(cfg,client)
        except Exception as exc: raise SSOError('Découverte : '+diagnostic(exc)) from None
        try: token=json_response(client.post(doc['token_endpoint'],data={
            'grant_type':'authorization_code','code':code,'redirect_uri':cfg['base_url']+'/api/auth/sso/callback',
            'client_id':cfg['client_id'],'client_secret':cfg['client_secret'],'code_verifier':flow['verifier']}))
        except Exception as exc: raise SSOError('Échange du code : '+diagnostic(exc)) from None
        try: claims=verify_token(token.get('id_token'),cfg,doc,flow,client)
        except Exception as exc: raise SSOError('Validation du jeton : '+diagnostic(exc)) from None
    try: return provision(cfg,rev,claims),rev,flow['next']
    except Exception as exc: raise SSOError('Identité et groupes : '+diagnostic(exc)) from None
