import pytest
from cryptography.fernet import Fernet
from app import backups, config, db

def test_verify_authenticated_archive(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    monkeypatch.setattr(config,'VAULT_KEY',Fernet.generate_key().decode())
    db.initialize()
    name=backups.create()
    result=backups.verify(name)
    assert result['valid'] and result['counts']['jobs']==0
    p=backups.path_for(name)
    p.write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='altérée'):
        backups.verify(name)
