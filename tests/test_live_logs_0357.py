from app import live_logs


def test_redaction_across_packets():
    r=live_logs.StreamRedactor({'token':'example-secret'})
    output=r.feed(b'hello example-')+r.feed(b'secret world')+r.feed(final=True)
    assert output==b'hello [SECRET] world'


def test_live_registry_bound_and_lifecycle():
    append,finish=live_logs.begin(42,{'id':'one','name':'Deploy'},1)
    try:
        append(b'x'*(live_logs.LIVE_BYTES+100))
        append(b'PLAY RECAP')
        data=live_logs.snapshot(42)
        assert data['attempt']==1
        assert data['output'].endswith('PLAY RECAP')
        assert len(data['output'])==live_logs.LIVE_BYTES
        assert live_logs.snapshot(43) is None
    finally:
        finish()
    assert live_logs.snapshot(42) is None


def test_old_attempt_cannot_modify_new_attempt():
    a,old=live_logs.begin(42,{'id':'one','name':'Deploy'},1)
    b,new=live_logs.begin(42,{'id':'one','name':'Deploy'},2)
    try:
        a(b'old')
        old()
        b(b'new')
        assert live_logs.snapshot(42)['output']=='new'
    finally:
        new()


def test_live_api_requires_run_view_permission(monkeypatch):
    from app import db, security
    from app.main import app
    from fastapi.testclient import TestClient
    db.initialize()
    with db.session() as con:
        run_id=con.execute(
            "INSERT INTO runs (job_name,steps_snapshot,status,trigger,requested_by,queued_at) VALUES (?,?,?,?,?,?)",
            ('Live test','[]','running','manual','test',db.now())).lastrowid
    append,finish=live_logs.begin(run_id,{'id':'deploy','name':'Deploy'},1)
    try:
        append(b'PLAY [Deploy]')
        client=TestClient(app)
        url=f'/api/runs/{run_id}/live'
        assert client.get(url).status_code==401
        monkeypatch.setattr(security,'require',lambda *a,**kw:{'role':'viewer','groups_json':[]})
        assert client.get(url).status_code==403
        monkeypatch.setattr(security,'require',lambda *a,**kw:{'role':'admin'})
        response=client.get(url)
        assert response.status_code==200
        assert response.json()['active']['output']=='PLAY [Deploy]'
        with db.session() as con:
            con.execute("UPDATE runs SET status='success' WHERE id=?",(run_id,))
        assert client.get(url).json()['active'] is None
    finally:
        finish()
        with db.session() as con:
            con.execute('DELETE FROM runs WHERE id=?',(run_id,))


def test_legacy_step_without_name():
    append, finish = live_logs.begin(42, {'id': 'legacy', 'type': 'ssh'}, 1)
    try:
        append(b'output')
        assert live_logs.snapshot(42)['name'] == 'legacy'
    finally:
        finish()
