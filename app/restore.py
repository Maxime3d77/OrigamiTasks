"""Offline restore preparation, invoked only by the host worker in a one-shot container."""
import os
import sqlite3
import tempfile
from pathlib import Path
from cryptography.fernet import Fernet
from . import backups, config, db

def prepare(name):
    backups.verify(name)
    source=backups.path_for(name)
    raw=Fernet(config.VAULT_KEY.encode()).decrypt(source.read_bytes())
    # Keep a verified encrypted copy of the pre-restore database.
    safety=backups.create()
    backups.verify(safety)
    with tempfile.TemporaryDirectory(prefix='restore-',dir=config.DATA) as tmp:
        staged=Path(tmp)/'restored.db'
        staged.write_bytes(raw)
        staged.chmod(0o600)
        # Apply migrations to the staged database only.
        original=config.DB
        config.DB=staged
        try:
            db.initialize()
            with db.session() as con:
                con.execute('BEGIN IMMEDIATE')
                # Preserve definitions and history, but never replay old work.
                con.execute('UPDATE jobs SET enabled=0,next_run_at=NULL')
                con.execute("UPDATE runs SET status='interrupted',finished_at=?,error='Restauration : exécution neutralisée' WHERE status IN ('queued','running','cancelling')",(db.now(),))
                con.execute("UPDATE agent_tasks SET status='interrupted',lease_hash=NULL WHERE status IN ('queued','claimed','running')")
                for table in ('agent_deploy_targets','agent_deploy_batches','agent_update_jobs'):
                    con.execute("UPDATE "+table+" SET status='interrupted',finished_at=? WHERE status IN ('queued','running','awaiting_heartbeat')",(db.now(),))
                con.execute("UPDATE updates SET status='failed',finished_at=?,message='Restauration : opération neutralisée' WHERE status IN ('queued','running')",(db.now(),))
                con.execute("UPDATE backup_schedule SET enabled=0,next_at=NULL,last_status='',last_message=''")
                con.execute('UPDATE zabbix_rules SET enabled=0')
                con.execute('UPDATE backup_external SET enabled=0')
                con.execute('UPDATE backup_sftp SET enabled=0')
                con.execute('UPDATE backup_alerts SET enabled=0')
                for table in ('backup_copies','backup_sftp_copies'):
                    con.execute("UPDATE "+table+" SET status='failed',message='Restauration : transfert neutralisé' WHERE status IN ('queued','running')")
                con.execute('DELETE FROM sessions')
                con.execute('DELETE FROM sso_pending')
                con.execute("INSERT INTO audit(actor,action,target,detail,created_at) VALUES (?,?,?,?,?)",('maintenance','backup.restore',name,'Sauvegarde préalable : '+safety,db.now()))
            with sqlite3.connect(staged) as con:
                con.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                con.execute('PRAGMA journal_mode=DELETE')
                if con.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or con.execute('PRAGMA foreign_key_check').fetchone():
                    raise ValueError('Base restaurée invalide')
        finally:
            config.DB=original
        # The host must have stopped all live SQLite users.
        with sqlite3.connect(original) as con:
            con.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            con.execute('PRAGMA journal_mode=DELETE')
        rollback=config.DATA/'restore-rollback.db'
        if rollback.exists():
            raise ValueError('Une base de retour arrière existe déjà')
        os.link(original,rollback)
        os.replace(staged,original)
    return safety

if __name__=='__main__':
    import sys
    if len(sys.argv)!=2:
        raise SystemExit('archive required')
    print(prepare(sys.argv[1]))
