from fastapi.testclient import TestClient
from app import db,security
from app.main import app


def test_archive_and_restore_history(monkeypatch):
    db.initialize()
    user={'role':'admin','username':'test-admin','id':910001}
    monkeypatch.setattr(security,'get_user',lambda *a,**kw:user)
    client=TestClient(app)
    name='Archive regression unique'
    ids=[]
    with db.session() as con:
        for status in ('success','failed','interrupted','cancelled','queued','running','cancelling'):
            ids.append(con.execute('INSERT INTO runs (job_name,steps_snapshot,status,trigger,requested_by,queued_at) VALUES (?,?,?,?,?,?)',
                                   (name,'[]',status,'manual','test',db.now())).lastrowid)
        con.execute('INSERT INTO step_runs(run_id,step_id,name,type,status,output,started_at,finished_at) VALUES (?,?,?,?,?,?,?,?)',
                    (ids[0],'a','Example','ssh','success','kept output',db.now(),db.now()))
        con.execute('UPDATE runs SET source_run_id=? WHERE id=?',(ids[0],ids[4]))
    try:
        scope={'action':'archive','q':name}
        url='/api/admin/runs/archive'
        before=client.get('/api/summary').json()
        assert client.get('/api/runs',params={'q':name,'status':'errors'}).json()['total']==2
        assert client.get('/api/runs',params={'q':name,'status':'active'}).json()['total']==3
        preview=client.post(url,json=dict(scope,preview=True)).json()
        assert preview['count']==4
        user['role']='viewer'
        assert client.post(url,json=dict(scope,preview=True)).status_code==403
        user['role']='admin'
        assert client.post(url,json=dict(scope,max_id=preview['max_id'],expected_count=99)).status_code==409
        assert client.post(url,json=dict(scope,max_id=preview['max_id'],expected_count=4)).json()['count']==4
        assert client.get('/api/runs',params={'q':name}).json()['total']==3
        assert client.get('/api/runs',params={'q':name,'archive':'archived'}).json()['total']==4
        assert client.get('/api/runs',params={'q':name,'archive':'all'}).json()['total']==7
        after=client.get('/api/summary').json()
        assert after['success']==before['success']-1
        assert after['failed']==before['failed']-2
        assert after['running']==before['running']
        assert client.get(f'/api/runs/{ids[0]}').json()['steps'][0]['output']=='kept output'
        with db.session() as con:
            assert con.execute('SELECT source_run_id FROM runs WHERE id=?',(ids[4],)).fetchone()[0]==ids[0]
        scope={'action':'restore','q':name,'status':'errors'}
        preview=client.post(url,json=dict(scope,preview=True)).json()
        assert preview['count']==2
        assert client.post(url,json=dict(scope,max_id=preview['max_id'],expected_count=2)).json()['count']==2
        assert client.get('/api/runs',params={'q':name,'status':'errors'}).json()['total']==2
        assert client.post(url,json={'action':'archive','status':'running','preview':True}).status_code==422
    finally:
        with db.session() as con:
            con.execute('UPDATE runs SET source_run_id=NULL WHERE id=?',(ids[4],))
            con.execute('DELETE FROM runs WHERE job_name=?',(name,))
