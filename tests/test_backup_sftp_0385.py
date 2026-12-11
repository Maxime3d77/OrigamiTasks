import pytest
from app import backup_sftp,db,config,backups,security
from cryptography.fernet import Fernet

def test_sftp_queue(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    monkeypatch.setattr(config,'VAULT_KEY',Fernet.generate_key().decode())
    db.initialize()
    with db.session() as con:
        cid=con.execute("INSERT INTO credentials(name,kind,encrypted_payload,created_at,updated_at) VALUES (?,?,?,?,?)",('SFTP','ssh',security.encrypt(dict(host='backup.example.org',username='backup',password='test-only')),db.now(),db.now())).lastrowid
    backup_sftp.save(dict(enabled=True,credential_id=cid,remote_path='/backups'))
    name='origami-20261211T010000Z-000000000001.fernet'
    (backups.directory()/name).write_bytes(b'test')
    backup_sftp.enqueue(name)
    backup_sftp.enqueue(name)
    assert len(backup_sftp.settings()['copies'])==1
    monkeypatch.setattr(backup_sftp,'copy',lambda *args:None)
    backup_sftp.tick()
    assert backup_sftp.settings()['copies'][0]['status']=='success'
    backup_sftp.save(dict(enabled=True,credential_id=cid,remote_path='/new-backups'))
    assert backup_sftp.settings()['copies'][0]['status']=='failed'
    with pytest.raises(ValueError): backup_sftp.validate_path('/backups/../other')
