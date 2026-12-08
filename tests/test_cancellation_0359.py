import subprocess
import sys
import time
from app import cancellation, executor, engine


def test_duration(monkeypatch):
    monkeypatch.setattr(cancellation.time,'monotonic',lambda: 3800.9)
    ctx={'started_monotonic':100.0}
    assert executor.interpolate('{{ run.duration }} / {{ run.duration_seconds }}',ctx)=='1 h 01 min 40 s / 3700'


def test_remote_wrapper_normal_exit():
    p=subprocess.Popen([sys.executable,'-u','-c',cancellation.REMOTE_WRAPPER,'printf ready'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    assert p.stdout.read(5)==b'ready'
    assert p.wait(timeout=5)==0
    p.stdin.close()


def test_remote_wrapper_cancels_only_its_command():
    p=subprocess.Popen([sys.executable,'-u','-c',cancellation.REMOTE_WRAPPER,'echo ready; sleep 60'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        assert p.stdout.readline()==b'ready\n'
        p.stdin.write(b'cancel\n');p.stdin.flush()
        assert p.wait(timeout=8)==130
    finally:
        if p.poll() is None: p.kill()
        p.stdin.close()


def test_cancel_graph_no_failure_branch_or_retry(monkeypatch):
    calls=[]
    recorded=[]
    stop=False
    monkeypatch.setattr(engine,'record_step',lambda *a,**kw:recorded.append(a))
    def execute(step,ctx):
        nonlocal stop
        calls.append(step['id'])
        stop=True
        return {'status':'failed','exit_code':130,'output':'partial output'}
    steps=[{'id':'one','name':'Deploy','type':'ansible','retries':3,'on_failure':'notify'},
           {'id':'notify','name':'Notify','type':'matrix'}]
    status,_=engine.run_graph(steps,42,execute,cancel_check=lambda:stop)
    assert status=='cancelled'
    assert calls==['one']
    assert recorded[0][2]=='cancelled'
    assert recorded[0][4]=='partial output'


def test_cancel_api_permissions_and_states(monkeypatch):
    from app import db, security
    from app.main import app
    from fastapi.testclient import TestClient
    db.initialize()
    with db.session() as con:
        ids=[con.execute(
            "INSERT INTO runs (job_name,steps_snapshot,status,trigger,requested_by,queued_at) VALUES (?,?,?,?,?,?)",
            ('Cancel test','[]',status,'manual','test',db.now())).lastrowid
            for status in ('queued','running','success')]
    try:
        client=TestClient(app)
        url=lambda n:f'/api/runs/{ids[n]}/cancel'
        assert client.post(url(0)).status_code==401
        monkeypatch.setattr(security,'require',lambda *a,**kw:{'role':'operator','username':'test','groups_json':[]})
        assert client.post(url(0)).status_code==403
        monkeypatch.setattr(security,'require',lambda *a,**kw:{'role':'admin','username':'test'})
        assert client.post(url(0)).json()['status']=='cancelled'
        assert client.post(url(0)).json()['status']=='cancelled'
        assert client.post(url(1)).json()['status']=='cancelling'
        assert client.post(url(2)).status_code==409
        with db.session() as con:
            row=con.execute('SELECT * FROM runs WHERE id=?',(ids[1],)).fetchone()
        monkeypatch.setattr(engine.notifications,'send',lambda *a:('disabled',''))
        engine.process(dict(row))
        with db.session() as con:
            row=con.execute('SELECT status,finished_at FROM runs WHERE id=?',(ids[1],)).fetchone()
        assert row['status']=='cancelled'
        assert row['finished_at']
    finally:
        with db.session() as con:
            con.executemany('DELETE FROM runs WHERE id=?',[(i,) for i in ids])
