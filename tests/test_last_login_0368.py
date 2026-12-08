from fastapi.testclient import TestClient
from app import db,security
from app.main import app


def test_last_login_backfill_and_success_only(monkeypatch):
    db.initialize()
    security.initialize_admin()
    name='regression-last-login-0368'
    actor={'id':0,'username':'test'}
    from app import local_accounts
    uid=local_accounts.save_user({'username':name,'display_name':'Example','role':'viewer','password':'test-local-password-over-12'},actor)
    try:
        admin=TestClient(app)
        assert admin.post('/api/login',json={'username':'admin','password':'test-admin-password-over-12'}).status_code==200
        def last():
            return next(x['last_login_at'] for x in admin.get('/api/users').json()['items'] if x['id']==uid)
        assert last() is None
        with db.session() as con:
            con.execute('UPDATE users SET created_at=? WHERE id=?',('2020-01-01T00:00:00+00:00',uid))
            for action,stamp in [('auth.login','2021-01-01T00:00:00+00:00'),('auth.login','2022-01-01T00:00:00+00:00'),('auth.failed','2023-01-01T00:00:00+00:00')]:
                con.execute('INSERT INTO audit(actor,action,target,created_at) VALUES (?,?,?,?)',(name,action,'login',stamp))
        db.initialize()
        assert last()=='2022-01-01T00:00:00+00:00'
        monkeypatch.setattr(db,'now',lambda:'2024-01-01T00:00:00+00:00')
        member=TestClient(app)
        assert member.post('/api/login',json={'username':name,'password':'incorrect'}).status_code==401
        assert last()=='2022-01-01T00:00:00+00:00'
        assert member.post('/api/login',json={'username':name,'password':'test-local-password-over-12'}).status_code==200
        assert last()=='2024-01-01T00:00:00+00:00'
        monkeypatch.setattr(db,'now',lambda:'2025-01-01T00:00:00+00:00')
        assert member.get('/api/me').status_code==200
        assert last()=='2024-01-01T00:00:00+00:00'
        db.initialize()
        assert last()=='2024-01-01T00:00:00+00:00'
    finally:
        with db.session() as con:
            con.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
            con.execute('DELETE FROM users WHERE id=?',(uid,))
            con.execute('DELETE FROM audit WHERE actor=?',(name,))


def test_ldap_success_uses_same_session_timestamp(monkeypatch):
    db.initialize()
    name='regression-ldap-last-login-0368'
    monkeypatch.setattr(security,'ldap_authenticate',lambda u,p:{'username':u,'display_name':'Example LDAP','role':'viewer','groups':[]} if u==name else None)
    monkeypatch.setattr(db,'now',lambda:'2024-02-01T00:00:00+00:00')
    try:
        client=TestClient(app)
        assert client.post('/api/login',json={'username':name,'password':'example-password'}).status_code==200
        with db.session() as con:
            row=con.execute('SELECT source,last_login_at FROM users WHERE username=?',(name,)).fetchone()
            assert row['source']=='ldap'
            assert row['last_login_at']=='2024-02-01T00:00:00+00:00'
    finally:
        with db.session() as con:
            con.execute('DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE username=?)',(name,))
            con.execute('DELETE FROM users WHERE username=?',(name,))
            con.execute('DELETE FROM audit WHERE actor=?',(name,))
