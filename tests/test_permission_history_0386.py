from app import db,config,permission_history

def test_acl_history(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    db.initialize()
    with db.session() as con:
        diff=permission_history.record(con,'folder','Production','admin',{'user_run':['42']},{'user_run':['43']})
        assert diff=={'user_run':{'added':['43'],'removed':['42']}}
        assert permission_history.record(con,'folder','Production','admin',{'user_run':['43']},{'user_run':['43']})=={}
        assert con.execute('SELECT COUNT(*) FROM permission_history').fetchone()[0]==1
