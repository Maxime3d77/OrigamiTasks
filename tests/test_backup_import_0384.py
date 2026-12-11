import pytest
from cryptography.fernet import Fernet
from app import backups, config, db

def test_import_archive(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    monkeypatch.setattr(config,'VAULT_KEY',Fernet.generate_key().decode())
    db.initialize()
    name=backups.create()
    upload=tmp_path/'upload.fernet'
    upload.write_bytes(backups.path_for(name).read_bytes())
    result=backups.import_archive(upload)
    assert result['valid'] and result['name']!=name
    assert not upload.exists()
    assert any(x['trigger']=='import' for x in backups.list_backups())
    upload.write_bytes(b'broken')
    with pytest.raises(ValueError):
        backups.import_archive(upload)
    assert len(backups.list_backups())==2
