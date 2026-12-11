from app import db, config, backups, backup_external

def test_external_queue(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    db.initialize()
    name='origami-20261211T010000Z-000000000001.fernet'
    (backups.directory()/name).write_bytes(b'test')
    backup_external.save(True)
    backup_external.enqueue(name)
    backup_external.enqueue(name)
    assert len(backup_external.settings()['copies'])==1
    assert backup_external.settings()['copies'][0]['status']=='queued'
