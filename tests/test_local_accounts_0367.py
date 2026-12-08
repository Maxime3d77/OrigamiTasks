from fastapi.testclient import TestClient
from app import db,security,local_accounts
from app.main import app


def test_local_account_group_and_revocation(monkeypatch):
    db.initialize()
    security.initialize_admin()
    client=TestClient(app)
    assert client.post('/api/login',json={'username':'admin','password':'test-admin-password-over-12'}).status_code==200
    headers={'X-CSRF-Token':client.cookies['origami_csrf']}
    name='regression-local-0367'
    group='regression-group-0367'
    password='test-local-password-over-12'
    uid=gid=None
    try:
        payload={'username':name,'display_name':'Local example','role':'operator','password':password,'enabled':True}
        assert client.post('/api/users',json=payload).status_code==403
        response=client.post('/api/users',json=payload,headers=headers)
        assert response.status_code==200,response.text
        uid=response.json()['id']
        assert client.post('/api/users',json=payload,headers=headers).status_code==409
        user=next(x for x in client.get('/api/users').json()['items'] if x['id']==uid)
        assert 'password_hash' not in user
        assert 'password' not in user
        response=client.post('/api/local-groups',json={'name':group,'members':[uid]},headers=headers)
        assert response.status_code==200,response.text
        gid=response.json()['id']
        monkeypatch.setattr(security,'ldap_authenticate',lambda *a:None)
        member=TestClient(app)
        response=member.post('/api/login',json={'username':name,'password':password})
        assert response.status_code==200,response.text
        key='local:'+group
        assert key in member.get('/api/me').json()['user']['groups']
        assert any(x['name']==key for x in client.get('/api/directory/groups',params={'q':group}).json()['items'])
        assert member.post('/api/local-groups',json={'name':'other'},headers={'X-CSRF-Token':member.cookies['origami_csrf']}).status_code==403
        assert security.can_job({'role':'operator','groups_json':[key]},{'acl_json':{'run':[key]}},'run')
        assert client.put(f'/api/local-groups/{gid}',json={'name':group,'members':[uid],'enabled':False},headers=headers).status_code==200
        assert key not in member.get('/api/me').json()['user']['groups']
        assert client.put(f'/api/users/{uid}',json=dict(payload,password='',enabled=False),headers=headers).status_code==200
        assert member.get('/api/me').status_code==401
        assert security.authenticate(name,password) is None
        admin=next(x for x in client.get('/api/users').json()['items'] if x['username']=='admin')
        assert client.put(f"/api/users/{admin['id']}",json={'username':'admin','display_name':'Admin','role':'viewer','enabled':True},headers=headers).status_code==409
    finally:
        with db.session() as con:
            if gid: con.execute('DELETE FROM local_groups WHERE id=?',(gid,))
            if uid:
                con.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
                con.execute('DELETE FROM users WHERE id=?',(uid,))
