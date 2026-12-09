import json
import time
from urllib.parse import parse_qs,urlsplit
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from app import config,db,security,sso
from app.main import app

ISSUER='https://identity.example.org/realms/example'
BASE='https://tasks.example.org'
USER='regression-sso-0369'

@pytest.fixture
def configured(monkeypatch):
    db.initialize()
    security.initialize_admin()
    monkeypatch.setattr(config,'COOKIE_SECURE',True)
    with db.session() as con:
        old=con.execute('SELECT * FROM sso_settings WHERE id=1').fetchone()
    settings=dict(enabled=True,issuer=ISSUER,base_url=BASE,client_id='origamitasks',
                  client_secret='example-client-secret',viewer_group=['readers','second-reader'],operator_group='operators',
                  admin_group='administrators')
    sso.save(settings,'test')
    try:
        yield settings
    finally:
        with db.session() as con:
            con.execute('DELETE FROM sso_pending')
            con.execute("DELETE FROM sessions WHERE auth_method='sso'")
            con.execute('DELETE FROM sso_identities WHERE user_id IN (SELECT id FROM users WHERE username=?)',(USER,))
            con.execute('DELETE FROM users WHERE username=?',(USER,))
            con.execute('DELETE FROM sso_settings')
            if old:
                con.execute('INSERT INTO sso_settings(id,encrypted_config,updated_at) VALUES (?,?,?)',tuple(old))

def test_oidc_complete_flow_and_replay(configured,monkeypatch):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    jwk=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update(kid='test-key',use='sig',alg='RS256')
    flow={}
    def handler(request):
        if request.url.path.endswith('/.well-known/openid-configuration'):
            return httpx.Response(200,json={'issuer':ISSUER,'authorization_endpoint':ISSUER+'/auth',
                'token_endpoint':ISSUER+'/token','jwks_uri':ISSUER+'/keys','id_token_signing_alg_values_supported':['RS256']})
        if request.url.path.endswith('/keys'):
            return httpx.Response(200,json={'keys':[jwk]})
        assert request.url.path.endswith('/token')
        data=parse_qs(request.content.decode())
        assert data['client_secret']==['example-client-secret']
        assert data['redirect_uri']==[BASE+'/api/auth/sso/callback']
        import base64,hashlib
        assert base64.urlsafe_b64encode(hashlib.sha256(data['code_verifier'][0].encode()).digest()).decode().rstrip('=')==flow['code_challenge'][0]
        now=int(time.time())
        token=jwt.encode(dict(iss=ISSUER,sub='test-subject',aud='origamitasks',iat=now,exp=now+120,
                              nonce=flow['nonce'][0],preferred_username=USER,name='Example',groups=['second-reader']),
                         key,algorithm='RS256',headers={'kid':'test-key'})
        return httpx.Response(200,json={'id_token':token})
    monkeypatch.setattr(sso,'http_client',lambda:httpx.Client(transport=httpx.MockTransport(handler)))
    client=TestClient(app,base_url=BASE)
    home=client.get('/').text
    assert 'id="ssoLogin" hidden' not in home
    assert 'autocomplete="on" hidden' in home
    assert client.get('/api/admin/sso').status_code==401
    start=client.get('/api/auth/sso/start',params={'next':'#/runs/123'},follow_redirects=False)
    assert start.status_code==303
    flow.update(parse_qs(urlsplit(start.headers['location']).query))
    assert flow['code_challenge_method']==['S256']
    params={'state':flow['state'][0],'code':'example-code'}
    other=TestClient(app,base_url=BASE)
    assert other.get('/api/auth/sso/callback',params=params,follow_redirects=False).headers['location']=='/?sso_error=1'
    callback=client.get('/api/auth/sso/callback',params=params,follow_redirects=False)
    assert callback.headers['location']=='/#/runs/123'
    user=client.get('/api/me').json()['user']
    assert user['source']=='sso' and user['role']=='viewer'
    assert user['username']==USER
    assert client.get('/api/admin/sso').status_code==403
    with db.session() as con:
        assert con.execute('SELECT last_login_at FROM users WHERE username=?',(USER,)).fetchone()[0]
    assert client.get('/api/auth/sso/callback',params=params,follow_redirects=False).headers['location']=='/?sso_error=1'
    admin=TestClient(app,base_url=BASE)
    assert admin.post('/api/login',json={'username':'admin','password':'test-admin-password-over-12'}).status_code==200
    public=admin.get('/api/admin/sso').json()
    assert public['has_client_secret'] and 'client_secret' not in public
    assert admin.put('/api/admin/sso',json={'enabled':False}).status_code==403
    headers={'X-CSRF-Token':admin.cookies['origami_csrf']}
    assert admin.put('/api/admin/sso',json={'enabled':False},headers=headers).status_code==200
    assert client.get('/api/me').status_code==401
    assert admin.get('/api/me').status_code==200
    assert 'id="ssoLogin" hidden' in admin.get('/').text

def test_local_collision_and_missing_groups(configured):
    cfg,rev=sso.current()
    with pytest.raises(sso.SSOError):
        sso.provision(cfg,rev,dict(preferred_username='admin',sub='unrelated',groups=['administrators']))
    with pytest.raises(sso.SSOError):
        sso.provision(cfg,rev,dict(preferred_username=USER,sub='unrelated',groups=['local:administrators']))
    assert sso.safe_next('https://example.org')==''
    assert sso.safe_next('#/jobs/42')=='#/jobs/42'

def test_wrong_nonce_issuer_audience_signature(configured):
    cfg,_=sso.current()
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    jwk=json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk['kid']='key'
    client=httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(200,json={'keys':[jwk]})))
    doc={'jwks_uri':ISSUER+'/keys'}
    now=int(time.time())
    claims=dict(iss=ISSUER,sub='test',aud='origamitasks',iat=now,exp=now+60,nonce='expected')
    def token(values,signer=key):
        return jwt.encode(dict(claims,**values),signer,algorithm='RS256',headers={'kid':'key'})
    assert sso.verify_token(token({}),cfg,doc,{'nonce':'expected'},client)['sub']=='test'
    for values in ({'nonce':'wrong'},{'aud':'other'},{'iss':'https://other.example.org'},{'exp':now-120}):
        with pytest.raises((sso.SSOError,jwt.PyJWTError)):
            sso.verify_token(token(values),cfg,doc,{'nonce':'expected'},client)
    with pytest.raises(jwt.PyJWTError):
        sso.verify_token(token({},rsa.generate_private_key(public_exponent=65537,key_size=2048)),cfg,doc,{'nonce':'expected'},client)
    client.close()
