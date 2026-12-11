"""Best-effort Matrix notifications for backup and external copy results."""
import hashlib
import threading
from . import db, security, integrations, maintenance

STOP=threading.Event()
LOCK=threading.Lock()

def settings():
    with db.session() as con:
        return dict(con.execute('SELECT * FROM backup_alerts WHERE id=1').fetchone())

def save(payload):
    if set(payload)!={'enabled','credential_id','room_id','on_success'} or type(payload['enabled']) is not bool or type(payload['on_success']) is not bool:
        raise ValueError('Paramètres de notification invalides')
    cid=payload['credential_id']; room=payload['room_id']
    if cid is not None and (type(cid) is not int or cid<=0): raise ValueError('Connexion Matrix invalide')
    if not isinstance(room,str) or len(room)>255 or (room and (room[0] not in '!#' or any(c.isspace() for c in room))):
        raise ValueError('Salon Matrix invalide')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if payload['enabled']:
            if not room or not con.execute("SELECT 1 FROM credentials WHERE id=? AND kind='matrix'",(cid,)).fetchone():
                raise ValueError('Connexion Matrix du coffre et salon requis')
        old=con.execute('SELECT enabled FROM backup_alerts WHERE id=1').fetchone()[0]
        if payload['enabled'] and not old:
            # Do not flood Matrix with historical results on first enable.
            for key,_,_,_ in candidates(con):
                con.execute("INSERT OR IGNORE INTO backup_alert_delivery VALUES (?,'skipped',?)",(key,db.now()))
        con.execute('UPDATE backup_alerts SET enabled=?,credential_id=?,room_id=?,on_success=? WHERE id=1',(int(payload['enabled']),cid,room,int(payload['on_success'])))
    return settings()

def candidates(con):
    for r in con.execute("SELECT id,trigger,status,archive FROM backup_events WHERE trigger IN ('manual','scheduled') AND status IN ('success','failed') ORDER BY id DESC LIMIT 100"):
        yield 'local-'+str(r['id']),'Sauvegarde '+('automatique' if r['trigger']=='scheduled' else 'manuelle'),r['status'],r['archive']
    for table,label in [('backup_copies','Copie NFS'),('backup_sftp_copies','Copie SFTP')]:
        for r in con.execute("SELECT archive,status,updated_at FROM "+table+" WHERE status IN ('success','failed') ORDER BY updated_at DESC LIMIT 100"):
            key=hashlib.sha256((table+'|'+r['archive']+'|'+r['status']+'|'+r['updated_at']).encode()).hexdigest()
            yield key,label,r['status'],r['archive']

def tick():
    if maintenance.restoring() or not LOCK.acquire(blocking=False): return
    try:
        with db.session() as con:
            con.execute('BEGIN IMMEDIATE')
            s=dict(con.execute('SELECT * FROM backup_alerts WHERE id=1').fetchone())
            if not s['enabled'] or maintenance.restoring(): return
            row=con.execute("SELECT encrypted_payload FROM credentials WHERE id=? AND kind='matrix'",(s['credential_id'],)).fetchone()
            for key,label,status,archive in candidates(con):
                if con.execute('SELECT 1 FROM backup_alert_delivery WHERE event_key=?',(key,)).fetchone(): continue
                if status=='success' and not s['on_success']:
                    con.execute("INSERT INTO backup_alert_delivery VALUES (?,'skipped',?)",(key,db.now()))
                    continue
                con.execute("INSERT INTO backup_alert_delivery VALUES (?,'sending',?)",(key,db.now()))
                break
            else: return
        try:
            if not row: raise ValueError('Connexion Matrix absente')
            cred=security.decrypt(row[0])
            message='OrigamiTasks — '+label+' : '+('réussie' if status=='success' else 'échec')
            if archive: message+='\nArchive : '+archive
            message+='\nConsulter Administration → Sauvegardes.'
            integrations.matrix_message(dict(room_id=s['room_id'],message=message),cred,'backup',key,12)
        except Exception as exc:
            result='failed'; detail='Notification Matrix : '+type(exc).__name__
        else: result='sent'; detail='Notification Matrix envoyée'
        with db.session() as con:
            con.execute('UPDATE backup_alert_delivery SET status=?,updated_at=? WHERE event_key=?',(result,db.now(),key))
            con.execute('UPDATE backup_alerts SET last_status=?,last_message=? WHERE id=1',(result,detail))
    finally: LOCK.release()

def loop():
    while not STOP.is_set():
        try: tick()
        except Exception as exc: print('backup alert error:',type(exc).__name__,flush=True)
        STOP.wait(10)

def start():
    STOP.clear()
    threading.Thread(target=loop,name='origami-backup-alerts',daemon=True).start()
