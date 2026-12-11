from cryptography.fernet import Fernet
from app import backups, config, db, restore

def test_restore_neutralizes_queued_work(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    monkeypatch.setattr(config,'VAULT_KEY',Fernet.generate_key().decode())
    db.initialize()
    with db.session() as con:
        jid=con.execute("INSERT INTO jobs(name,created_by,created_at,updated_at) VALUES (?,?,?,?)",('Test','admin',db.now(),db.now())).lastrowid
        con.execute("INSERT INTO runs(job_id,job_name,steps_snapshot,trigger,requested_by,queued_at) VALUES (?,?,?,?,?,?)",(jid,'Test','[]','manual','admin',db.now()))
    name=backups.create()
    safety=restore.prepare(name)
    assert backups.path_for(safety).exists()
    assert (tmp_path/'restore-rollback.db').exists()
    with db.session() as con:
        assert con.execute('SELECT enabled FROM jobs').fetchone()[0]==0
        assert con.execute('SELECT status FROM runs').fetchone()[0]=='interrupted'
