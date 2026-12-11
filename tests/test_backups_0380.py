import sqlite3
import pytest
from cryptography.fernet import Fernet
from app import backups, config, db

def test_encrypted_sqlite_backup(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'VAULT_KEY',Fernet.generate_key().decode())
    with db.session() as con:
        con.execute('CREATE TABLE sample(value TEXT)')
        con.execute("INSERT INTO sample VALUES ('test-value')")
    name=backups.create()
    p=backups.path_for(name)
    raw=p.read_bytes()
    assert b'SQLite format' not in raw
    restored=tmp_path/'restored.db'
    restored.write_bytes(Fernet(config.VAULT_KEY.encode()).decrypt(raw))
    with sqlite3.connect(restored) as con:
        assert con.execute('SELECT value FROM sample').fetchone()[0]=='test-value'
    assert backups.list_backups()[0]['name']==name
    with pytest.raises(ValueError):
        backups.path_for('../origamitasks.db')
