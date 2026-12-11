import pytest
from app import backups, backup_alerts, config, db, security
from cryptography.fernet import Fernet

def test_management(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    monkeypatch.setattr(config,'VAULT_KEY',Fernet.generate_key().decode())
    db.initialize()
    a='origami-20261211T010000Z-000000000001.fernet'
    b='origami-20261211T010000Z-000000000002.fernet'
    (backups.directory()/a).write_bytes(b'test')
    with pytest.raises(ValueError): backups.delete(a)
    (backups.directory()/b).write_bytes(b'test')
    assert backups.storage()['count']==2
    backups.delete(a)
    assert backups.storage()['count']==1
    with db.session() as con:
        cid=con.execute("INSERT INTO credentials(name,kind,encrypted_payload,created_at,updated_at) VALUES (?,?,?,?,?)",('Matrix','matrix',security.encrypt(dict(homeserver='https://matrix.example.org',token='test-only')),db.now(),db.now())).lastrowid
    backup_alerts.save(dict(enabled=True,credential_id=cid,room_id='!test:example.org',on_success=False))
    backups.record_event('manual','failed',message='secret should not be sent')
    sent=[]
    monkeypatch.setattr(backup_alerts.integrations,'matrix_message',lambda opts,*args:sent.append(opts['message']))
    backup_alerts.tick()
    backup_alerts.tick()
    assert len(sent)==1 and 'secret' not in sent[0]
