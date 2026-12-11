from app import db,config,engine,execution_policy

def test_admission(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    db.initialize()
    execution_policy.save_settings({'max_parallel':2,'prevent_overlap':True})
    with db.session() as con:
        for i in range(1,4):
            con.execute("INSERT INTO jobs(id,name,created_by,created_at,updated_at) VALUES (?,?,?,?,?)",(i,str(i),'test',db.now(),db.now()))
        for i,j in enumerate((1,1,2,3),1):
            con.execute("INSERT INTO runs(id,job_id,job_name,steps_snapshot,trigger,requested_by,queued_at) VALUES (?,?,?,?,?,?,?)",(i,j,str(j),'[]','manual','test',db.now()))
    execution_policy.save_policy(1,{'priority':5,'resource':'shared'})
    execution_policy.save_policy(2,{'priority':0,'resource':'shared'})
    assert engine.take()['id']==1
    assert engine.take()['id']==4
    assert engine.take() is None
    with db.session() as con:
        con.execute("UPDATE runs SET status='success' WHERE id=1")
    assert engine.take()['id']==2
