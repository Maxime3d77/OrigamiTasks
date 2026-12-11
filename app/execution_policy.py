"""Controller-side queue admission and administrative policies."""
import re
from . import db,config

def settings(con):
    row=con.execute('SELECT * FROM execution_settings WHERE id=1').fetchone()
    return dict(row) if row else {'max_parallel':max(1,min(config.WORKERS,8)),'prevent_overlap':1}

def save_settings(payload):
    if set(payload)!={'max_parallel','prevent_overlap'} or type(payload['max_parallel']) is not int or not 1<=payload['max_parallel']<=8 or type(payload['prevent_overlap']) is not bool:
        raise ValueError('Limite de 1 à 8 exécutions et option anti-chevauchement requises')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute('UPDATE execution_settings SET max_parallel=?,prevent_overlap=? WHERE id=1',(payload['max_parallel'],int(payload['prevent_overlap'])))
        return settings(con)

def save_policy(job_id,payload):
    if set(payload)!={'priority','resource'} or type(payload['priority']) is not int or not -10<=payload['priority']<=10:
        raise ValueError('Priorité comprise entre -10 et 10')
    resource=payload['resource']
    if not isinstance(resource,str) or not re.fullmatch(r'[a-zA-Z0-9_.:-]{0,80}',resource):
        raise ValueError('Nom de ressource invalide')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if not con.execute('SELECT 1 FROM jobs WHERE id=?',(job_id,)).fetchone(): raise ValueError('Workflow introuvable')
        con.execute('INSERT INTO execution_policies(job_id,priority,resource) VALUES (?,?,?) ON CONFLICT(job_id) DO UPDATE SET priority=excluded.priority,resource=excluded.resource',(job_id,payload['priority'],resource.lower()))

def candidate(con):
    s=settings(con)
    if con.execute("SELECT COUNT(*) FROM runs WHERE status IN ('running','cancelling')").fetchone()[0]>=s['max_parallel']: return None
    return con.execute("""
        SELECT r.*,COALESCE(p.resource,'') AS admission_resource
        FROM runs r LEFT JOIN execution_policies p ON p.job_id=r.job_id
        WHERE r.status='queued'
        AND (?=0 OR r.job_id IS NULL OR NOT EXISTS(
          SELECT 1 FROM runs active WHERE active.job_id=r.job_id AND active.status IN ('running','cancelling')))
        AND (COALESCE(p.resource,'')='' OR NOT EXISTS(
          SELECT 1 FROM runs active WHERE active.claimed_resource=p.resource AND active.status IN ('running','cancelling')))
        ORDER BY COALESCE(p.priority,0) DESC,r.id LIMIT 1
    """,(s['prevent_overlap'],)).fetchone()
