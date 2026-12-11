import json
from app import db,config,security

def test_folder_inheritance(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    db.initialize()
    with db.session() as con:
        con.execute('INSERT INTO folder_permissions VALUES (?,?)',('Production',json.dumps({'user_run':['42'],'logs':['ops']})))
    user={'id':42,'role':'operator','groups_json':['ops']}
    job={'folder':'Production/Linux','acl_json':{}}
    assert security.can_job(user,job,'run')
    assert security.can_job(user,job,'logs')
    assert not security.can_job(user,job,'edit')
    assert not security.can_job(user,dict(job,folder='Production2/Linux'),'run')
    assert not security.can_job(dict(user,role='viewer'),job,'run')
