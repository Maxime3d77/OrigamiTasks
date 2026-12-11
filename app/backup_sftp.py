"""Encrypted backup copy over strictly authenticated SFTP, no remote shell."""
import hashlib
import posixpath
import re
import stat
import threading
import time
from contextlib import contextmanager
from secrets import token_hex
from . import config, db, backups, security, connections, ssh_keys, maintenance

STOP=threading.Event()
LOCK=threading.Lock()

def settings():
    with db.session() as con:
        row=dict(con.execute('SELECT * FROM backup_sftp WHERE id=1').fetchone())
        row['copies']=[dict(r) for r in con.execute('SELECT archive,status,message,updated_at,revision FROM backup_sftp_copies ORDER BY updated_at DESC LIMIT 100')]
        return row

def validate_path(path):
    if not isinstance(path,str) or not re.fullmatch(r'/[A-Za-z0-9._/-]{1,250}',path) or any(x in ('','.','..') for x in path.split('/')[1:]):
        raise ValueError('Répertoire SFTP absolu dédié requis, sans traversée de chemin')
    return path

def credential(con,cid):
    row=con.execute("SELECT * FROM credentials WHERE id=? AND kind='ssh'",(cid,)).fetchone()
    if not row: raise ValueError('Connexion SSH du coffre introuvable')
    v=security.decrypt(row['encrypted_payload'])
    if not v.get('host') or not v.get('username') or not (v.get('private_key') or v.get('password')):
        raise ValueError('Connexion SSH complète (hôte, utilisateur, authentification) requise')
    return v

def save(payload):
    if set(payload)!={'enabled','credential_id','remote_path'} or type(payload['enabled']) is not bool:
        raise ValueError('Paramètres SFTP invalides')
    cid=payload['credential_id']
    if cid is not None and (type(cid) is not int or cid<=0): raise ValueError('Connexion invalide')
    path=validate_path(payload['remote_path'])
    with LOCK,db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if payload['enabled'] or cid is not None: credential(con,cid)
        old=con.execute('SELECT * FROM backup_sftp WHERE id=1').fetchone()
        changed=old['credential_id']!=cid or old['remote_path']!=path
        if changed:
            con.execute("UPDATE backup_sftp_copies SET status='failed',message='Destination modifiée ; relancer la copie' WHERE status IN ('queued','running','success')")
        con.execute('UPDATE backup_sftp SET enabled=?,credential_id=?,remote_path=?,revision=revision+? WHERE id=1',(int(payload['enabled']),cid,path,int(changed)))
    return settings()

def enqueue(name,force=False):
    backups.path_for(name)
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        s=con.execute('SELECT * FROM backup_sftp WHERE id=1').fetchone()
        if not s['enabled']:
            if force: raise ValueError('Destination SFTP désactivée')
            return
        con.execute("INSERT INTO backup_sftp_copies(archive,status,updated_at,revision) VALUES (?,'queued',?,?) ON CONFLICT(archive) DO UPDATE SET status='queued',message='',updated_at=excluded.updated_at,revision=excluded.revision WHERE backup_sftp_copies.status='failed'",(name,db.now(),s['revision']))

@contextmanager
def session(values):
    import paramiko
    client=paramiko.SSHClient()
    try:
        # Never TOFU for a backup target, regardless of global policy.
        if config.KNOWN_HOSTS.is_file(): client.load_host_keys(str(config.KNOWN_HOSTS))
        client.set_missing_host_key_policy(ssh_keys.strict_host_key_policy())
        params=dict(hostname=connections.safe_host(values['host']),port=int(values.get('port') or 22),username=values['username'],timeout=10,banner_timeout=10,auth_timeout=10,look_for_keys=False,allow_agent=False)
        if values.get('private_key'): params['pkey']=ssh_keys.load_private_key(values['private_key'],values.get('passphrase'))
        else: params['password']=values['password']
        client.connect(**params)
        with client.open_sftp() as sftp:
            sftp.get_channel().settimeout(15)
            yield sftp
    finally:
        client.close()

def digest(stream,deadline):
    h=hashlib.sha256()
    while True:
        if time.monotonic()>deadline: raise TimeoutError('Transfert trop long')
        chunk=stream.read(1024*1024)
        if not chunk: return h.digest()
        h.update(chunk)

def copy(name,s,values):
    src=backups.path_for(name)
    dest=posixpath.join(validate_path(s['remote_path']),name)
    temp=dest+'.part-'+token_hex(8)
    deadline=time.monotonic()+300
    with session(values) as remote:
        with src.open('rb') as f: expected=digest(f,deadline)
        try:
            existing=remote.lstat(dest)
        except FileNotFoundError: existing=None
        if existing is not None:
            if not stat.S_ISREG(existing.st_mode): raise ValueError('Destination non régulière')
            with remote.open(dest,'rb') as f:
                if digest(f,deadline)!=expected: raise ValueError('Archive distante différente')
            return
        try:
            with remote.open(temp,'wx') as out,src.open('rb') as inp:
                while True:
                    if time.monotonic()>deadline: raise TimeoutError('Transfert trop long')
                    chunk=inp.read(1024*1024)
                    if not chunk: break
                    out.write(chunk)
            remote.chmod(temp,0o600)
            with remote.open(temp,'rb') as f:
                if digest(f,deadline)!=expected: raise ValueError('Contrôle SHA-256 en échec')
            # Standard SFTP rename must fail if destination exists (not posix_rename).
            remote.rename(temp,dest)
        finally:
            try: remote.remove(temp)
            except OSError: pass

def tick():
    if maintenance.restoring() or not LOCK.acquire(blocking=False): return
    try:
        with db.session() as con:
            con.execute('BEGIN IMMEDIATE')
            if maintenance.restoring(): return
            s=dict(con.execute('SELECT * FROM backup_sftp WHERE id=1').fetchone())
            if not s['enabled']: return
            row=con.execute("SELECT archive FROM backup_sftp_copies WHERE status='queued' AND revision=? ORDER BY updated_at LIMIT 1",(s['revision'],)).fetchone()
            if not row:return
            name=row[0]
            con.execute("UPDATE backup_sftp_copies SET status='running',updated_at=? WHERE archive=?",(db.now(),name))
        try:
            with db.session() as con: values=credential(con,s['credential_id'])
            copy(name,s,values)
        except Exception as exc:
            status='failed'
            message='Échec SFTP : '+type(exc).__name__
        else: status='success';message='Copie SFTP vérifiée SHA-256'
        with db.session() as con:
            con.execute('UPDATE backup_sftp_copies SET status=?,message=?,updated_at=? WHERE archive=?',(status,message,db.now(),name))
        db.audit('scheduler','backup.sftp.'+status,name,message)
    finally: LOCK.release()

def loop():
    while not STOP.is_set():
        try: tick()
        except Exception as exc: print('backup sftp error:',type(exc).__name__,flush=True)
        STOP.wait(5)

def start():
    STOP.clear()
    threading.Thread(target=loop,name='origami-backup-sftp',daemon=True).start()
