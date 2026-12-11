"""Consistent, encrypted database exports; recovery key held separately."""
import os
import shutil
import re
import sqlite3
import tempfile
import threading
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path
from secrets import token_hex
from cryptography.fernet import Fernet
from . import config, db

LOCK=threading.Lock()
NAME=re.compile(r'origami-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\.fernet')
MAX_BYTES=128*1024*1024

def directory():
    p=config.DATA/'secure-backups'
    p.mkdir(mode=0o700,parents=True,exist_ok=True)
    return p

def path_for(name):
    if not NAME.fullmatch(name):
        raise ValueError('Nom de sauvegarde invalide')
    p=directory()/name
    if p.is_symlink() or not p.is_file():
        raise FileNotFoundError(name)
    return p

def list_backups():
    with db.session() as con:
        try: origins={r[0]:r[1] for r in con.execute("SELECT archive,trigger FROM backup_events WHERE status='success' AND archive!='' ORDER BY id")}
        except sqlite3.OperationalError: origins={}
    return [{'name':p.name,'bytes':p.stat().st_size,'trigger':origins.get(p.name,'manual'),
             'created_at':datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat()}
            for p in sorted(directory().iterdir(),reverse=True)
            if NAME.fullmatch(p.name) and not p.is_symlink() and p.is_file()]

def create(trigger='manual'):
    if not LOCK.acquire(blocking=False):
        raise ValueError('Une sauvegarde est déjà en cours')
    try:
        # Keep plaintext inside a private temporary directory and never serve it.
        with tempfile.TemporaryDirectory(prefix='backup-',dir=directory()) as tmp:
            snapshot=Path(tmp)/'snapshot.db'
            with db.session() as src:
                pages=src.execute('PRAGMA page_count').fetchone()[0]
                size=src.execute('PRAGMA page_size').fetchone()[0]
                if pages*size>MAX_BYTES:
                    raise ValueError('Base trop volumineuse pour cet export ; utiliser une sauvegarde hôte')
                if shutil.disk_usage(directory()).free < pages*size*3+16*1024*1024:
                    raise ValueError('Espace libre insuffisant pour créer une sauvegarde')
                dst=sqlite3.connect(snapshot)
                try:
                    src.backup(dst,pages=256)
                    if dst.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
                        raise ValueError('Contrôle SQLite en échec')
                finally:
                    dst.close()
            if snapshot.stat().st_size>MAX_BYTES:
                raise ValueError('Base trop volumineuse pour cet export')
            encrypted=Fernet(config.VAULT_KEY.encode()).encrypt(snapshot.read_bytes())
            name='origami-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+token_hex(6)+'.fernet'
            temp=Path(tmp)/'encrypted'
            with temp.open('xb') as stream:
                os.fchmod(stream.fileno(),0o600)
                stream.write(encrypted)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp,directory()/name)
            return name
    finally:
        LOCK.release()


STOP=threading.Event()
SCHEDULE_LOCK=threading.Lock()

def utc_now():
    return datetime.now(timezone.utc)

def next_occurrence(local_time, zone, now=None):
    now=now or utc_now()
    tz=ZoneInfo(zone)
    hour,minute=map(int,local_time.split(':'))
    day=now.astimezone(tz).date()
    # Resolve nonexistent spring-forward times to the first real minute
    # after the gap. For repeated autumn times, choose the first occurrence.
    for offset in range(3):
        naive=datetime.combine(day+timedelta(days=offset),datetime.min.time()).replace(hour=hour,minute=minute)
        for shift in range(181):
            candidate=(naive+timedelta(minutes=shift)).replace(tzinfo=tz,fold=0).astimezone(timezone.utc)
            if candidate.astimezone(tz).replace(tzinfo=None)==naive+timedelta(minutes=shift):
                break
        if candidate>now:
            return candidate.isoformat(timespec='seconds')
    raise ValueError('Impossible de calculer la prochaine sauvegarde')

def settings():
    with db.session() as con:
        return dict(con.execute('SELECT * FROM backup_schedule WHERE id=1').fetchone())

def save_settings(payload):
    if set(payload)!={'enabled','local_time','timezone','retention'}:
        raise ValueError('Paramètres de sauvegarde invalides')
    enabled,at,zone,retention=(payload[k] for k in ('enabled','local_time','timezone','retention'))
    if type(enabled) is not bool or not isinstance(at,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',at):
        raise ValueError('Horaire invalide')
    if not isinstance(zone,str) or len(zone)>100 or type(retention) is not int or not 1<=retention<=365:
        raise ValueError('Fuseau ou rétention invalide (1 à 365 archives)')
    try: ZoneInfo(zone)
    except (ZoneInfoNotFoundError,ValueError): raise ValueError('Fuseau horaire inconnu') from None
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        old=con.execute('SELECT * FROM backup_schedule WHERE id=1').fetchone()
        if old['last_status']=='running':
            raise ValueError('Une sauvegarde automatique est en cours')
        nxt=next_occurrence(at,zone) if enabled else None
        if enabled and old['enabled'] and old['local_time']==at and old['timezone']==zone and old['next_at']:
            nxt=old['next_at']
        con.execute('UPDATE backup_schedule SET enabled=?,local_time=?,timezone=?,retention=?,next_at=? WHERE id=1',
                    (int(enabled),at,zone,retention,nxt))
    return settings()

def events():
    with db.session() as con:
        return [dict(r) for r in con.execute('SELECT * FROM backup_events ORDER BY id DESC LIMIT 50')]

def record_event(trigger,status,archive='',message=''):
    with db.session() as con:
        con.execute('INSERT INTO backup_events(created_at,trigger,status,archive,message) VALUES (?,?,?,?,?)',
                    (db.now(),trigger,status,archive,message))

def prune(retention):
    # Only scheduler-created archives, and only after a new successful export.
    # Manual exports and older unclassified archives are never deleted.
    with db.session() as con:
        names=[r[0] for r in con.execute("SELECT archive FROM backup_events WHERE trigger='scheduled' AND status='success' ORDER BY id DESC")]
        protected={r[0] for r in con.execute("SELECT archive FROM backup_copies WHERE status IN ('queued','running','failed') UNION SELECT archive FROM backup_sftp_copies WHERE status IN ('queued','running','failed')")}
    existing=[]
    for name in dict.fromkeys(names):
        try: existing.append(path_for(name))
        except (ValueError,FileNotFoundError): continue
    for p in existing[retention:]:
        if p.name not in protected: p.unlink(missing_ok=True)

def tick():
    from . import maintenance
    if maintenance.restoring(): return
    if not SCHEDULE_LOCK.acquire(blocking=False):
        return
    try:
        now=utc_now()
        with db.session() as con:
            con.execute('BEGIN IMMEDIATE')
            if maintenance.restoring(): return
            s=con.execute('SELECT * FROM backup_schedule WHERE id=1').fetchone()
            if not s or not s['enabled'] or not s['next_at'] or datetime.fromisoformat(s['next_at'])>now:
                return
            # Claim one due occurrence durably. No burst of missed backups
            # after downtime; the next occurrence is calculated from now.
            con.execute("UPDATE backup_schedule SET next_at=?,last_at=?,last_status='running',last_message='' WHERE id=1",
                        (next_occurrence(s['local_time'],s['timezone'],now),now.isoformat(timespec='seconds')))
        archive=''
        try:
            archive=create('scheduled')
        except Exception as exc:
            status='failed'
            message='Sauvegarde automatique impossible : '+type(exc).__name__
        else:
            status='success'
            message='Sauvegarde chiffrée créée'
        record_event('scheduled',status,archive,message)
        if status=='success':
            from . import backup_external
            backup_external.enqueue(archive)
            from . import backup_sftp
            backup_sftp.enqueue(archive)
            try: prune(s['retention'])
            except OSError: message+=' ; rétention en échec'
        with db.session() as con:
            con.execute('UPDATE backup_schedule SET last_status=?,last_message=? WHERE id=1',(status,message))
        db.audit('scheduler','backup.scheduled',archive or 'schedule',message)
    finally:
        SCHEDULE_LOCK.release()

def loop():
    while not STOP.is_set():
        try: tick()
        except Exception as exc:
            print('backup scheduler error:',type(exc).__name__,flush=True)
        STOP.wait(15)

def start():
    STOP.clear()
    threading.Thread(target=loop,name='origami-backups',daemon=True).start()


def verify(name):
    return verify_path(path_for(name),name)


def verify_path(p,name):
    """Authenticate and inspect an archive without changing the live database."""
    if not LOCK.acquire(blocking=False):
        raise ValueError('Une sauvegarde ou vérification est déjà en cours')
    try:
        if p.stat().st_size>MAX_BYTES*2:
            raise ValueError('Archive trop volumineuse')
        from cryptography.fernet import InvalidToken
        try:
            raw=Fernet(config.VAULT_KEY.encode()).decrypt(p.read_bytes())
        except InvalidToken:
            raise ValueError('Archive altérée ou clé de coffre incompatible') from None
        if len(raw)>MAX_BYTES or not raw.startswith(b'SQLite format 3\x00'):
            raise ValueError('Archive SQLite invalide')
        with tempfile.TemporaryDirectory(prefix='verify-',dir=directory()) as tmp:
            snapshot=Path(tmp)/'snapshot.db'
            snapshot.write_bytes(raw)
            con=sqlite3.connect(snapshot.as_uri()+'?mode=ro&immutable=1',uri=True)
            try:
                if con.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
                    raise ValueError('Contrôle SQLite en échec')
                if con.execute('PRAGMA foreign_key_check').fetchone():
                    raise ValueError('Références SQLite incohérentes')
                counts={}
                for table in ('jobs','users','credentials','runs','workflow_versions'):
                    counts[table]=con.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
            except sqlite3.DatabaseError:
                raise ValueError('Schéma ou base SQLite incompatible') from None
            finally:
                con.close()
        return {'name':name,'valid':True,'database_bytes':len(raw),'counts':counts,'verified_at':db.now()}
    finally:
        LOCK.release()


def restore_status():
    import json
    p=config.DATA/'restore-state.json'
    try: return json.loads(p.read_text())
    except (OSError,ValueError): return {}


def restore_supported():
    import time
    p=config.DATA/'restore-worker-heartbeat.json'
    try: return 0<=time.time()-p.stat().st_mtime<30
    except OSError: return False


def request_restore(name,actor):
    import json
    if not restore_supported():
        raise ValueError('Service de restauration hôte indisponible : redémarrer le service de maintenance après mise à jour')
    verify(name)
    p=config.DATA/'restore-request.json'
    # Exclusive publication, no arbitrary path or command from the web.
    with tempfile.TemporaryDirectory(prefix='restore-request-',dir=config.DATA) as tmp:
        staged=Path(tmp)/'request'
        staged.write_text(json.dumps({'name':name,'actor':actor,'requested_at':db.now()}))
        try: os.link(staged,p)
        except FileExistsError: raise ValueError('Une restauration est déjà demandée') from None
    return {'status':'queued'}


def import_archive(source):
    name='origami-'+utc_now().strftime('%Y%m%dT%H%M%SZ')+'-'+token_hex(6)+'.fernet'
    result=verify_path(source,name)
    os.chmod(source,0o600)
    os.replace(source,directory()/name)
    record_event('import','success',name,'Archive importée et vérifiée')
    return result


def storage():
    usage=shutil.disk_usage(directory())
    items=list_backups()
    return {'free_bytes':usage.free,'total_bytes':usage.total,
            'archive_bytes':sum(x['bytes'] for x in items),'count':len(items),
            'warning':usage.free<512*1024*1024 or usage.free/ max(1,usage.total)<0.1}

def delete(name):
    from . import maintenance
    if maintenance.restoring(): raise ValueError('Restauration en cours')
    if not LOCK.acquire(blocking=False): raise ValueError('Une opération de sauvegarde est en cours')
    try:
        with db.session() as con:
            con.execute('BEGIN IMMEDIATE')
            p=path_for(name)
            if maintenance.restoring(): raise ValueError('Restauration en cours')
            for table in ('backup_copies','backup_sftp_copies'):
                if con.execute("SELECT 1 FROM "+table+" WHERE archive=? AND status IN ('queued','running')",(name,)).fetchone():
                    raise ValueError('Un transfert de cette archive est en cours ou en attente')
            if len(list(directory().glob('origami-*.fernet')))<=1:
                raise ValueError('La dernière archive locale ne peut pas être supprimée')
            p.unlink()
    finally: LOCK.release()
