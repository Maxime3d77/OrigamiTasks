"""Queue encrypted archives for a fixed, host-managed NFS mount."""
from . import db, backups, config

def settings():
    with db.session() as con:
        row=con.execute('SELECT enabled FROM backup_external WHERE id=1').fetchone()
        copies=[dict(r) for r in con.execute('SELECT * FROM backup_copies ORDER BY updated_at DESC LIMIT 100')]
    import time
    try: online=0<=time.time()-(config.DATA/'backup-copy-heartbeat').stat().st_mtime<30
    except OSError: online=False
    return {'enabled':bool(row and row[0]),'copies':copies,'worker_online':online,'destination':'/mnt/origamitasks-backups'}

def save(enabled):
    if type(enabled) is not bool: raise ValueError('Paramètre invalide')
    with db.session() as con:
        con.execute('UPDATE backup_external SET enabled=? WHERE id=1',(int(enabled),))
    return settings()

def enqueue(name,force=False):
    backups.path_for(name)
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if not con.execute('SELECT enabled FROM backup_external WHERE id=1').fetchone()[0]:
            if force: raise ValueError('Destination externe désactivée')
            return
        con.execute("INSERT INTO backup_copies(archive,status,updated_at) VALUES (?,'queued',?) ON CONFLICT(archive) DO UPDATE SET status='queued',message='',updated_at=excluded.updated_at WHERE backup_copies.status='failed'",(name,db.now()))
