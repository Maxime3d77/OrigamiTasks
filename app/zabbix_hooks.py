"""Explicit, administrator-approved Zabbix remediation routes."""
import json
import re
import secrets
import hmac
from datetime import datetime, timezone, timedelta
from . import db, security

class HookError(ValueError):
    def __init__(self,message,status=422):
        super().__init__(message)
        self.status=status

def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r'[1-9][0-9]{0,19}',value):
        raise HookError('Identifiant Zabbix invalide')
    return value

def list_rules():
    with db.session() as con:
        return [dict(r) for r in con.execute('SELECT z.id,z.trigger_id,z.job_id,z.enabled,z.cooldown,j.name AS job_name FROM zabbix_rules z JOIN jobs j ON j.id=z.job_id ORDER BY z.id')]

def save(payload,rule_id=None):
    if set(payload)!={'trigger_id','job_id','enabled','cooldown'}:
        raise HookError('Configuration invalide')
    trigger=identifier(payload['trigger_id'])
    job=payload['job_id']; enabled=payload['enabled']; cooldown=payload['cooldown']
    if type(job) is not int or type(enabled) is not bool or type(cooldown) is not int or not 60<=cooldown<=86400:
        raise HookError('Workflow ou temporisation invalide (60 à 86400 secondes)')
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if not con.execute('SELECT 1 FROM jobs WHERE id=?',(job,)).fetchone():
            raise HookError('Workflow introuvable',404)
        if con.execute('SELECT 1 FROM zabbix_rules WHERE trigger_id=? AND id!=?',(trigger,rule_id or 0)).fetchone():
            raise HookError('Trigger déjà configuré',409)
        if rule_id is None:
            token=secrets.token_urlsafe(32)
            cur=con.execute('INSERT INTO zabbix_rules(trigger_id,job_id,enabled,cooldown,token_hash) VALUES (?,?,?,?,?)',(trigger,job,int(enabled),cooldown,security.sha(token)))
            return {'id':cur.lastrowid,'token':token}
        cur=con.execute('UPDATE zabbix_rules SET trigger_id=?,job_id=?,enabled=?,cooldown=? WHERE id=?',(trigger,job,int(enabled),cooldown,rule_id))
        if not cur.rowcount: raise HookError('Règle introuvable',404)
        return {'id':rule_id}

def receive(rule_id,token,payload):
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        rule=con.execute('SELECT * FROM zabbix_rules WHERE id=?',(rule_id,)).fetchone()
        if not rule or not token or len(token)>256 or not hmac.compare_digest(rule['token_hash'],security.sha(token)):
            raise HookError('Authentification refusée',401)
        if set(payload)!={'trigger_id','event_id','event_value'}:
            raise HookError('Événement invalide')
        trigger=identifier(payload['trigger_id']); event=identifier(payload['event_id'])
        if trigger!=rule['trigger_id'] or payload['event_value'] not in ('0','1'):
            raise HookError('Événement non autorisé',403)
        if payload['event_value']=='0':
            return {'status':'ignored_recovery'}
        if not rule['enabled']: raise HookError('Règle désactivée',403)
        prior=con.execute('SELECT status,run_id FROM zabbix_events WHERE rule_id=? AND event_id=?',(rule_id,event)).fetchone()
        if prior: return {'status':'duplicate','run_id':prior['run_id']}
        job=con.execute('SELECT * FROM jobs WHERE id=?',(rule['job_id'],)).fetchone()
        if not job or not job['enabled']: raise HookError('Workflow désactivé',409)
        cutoff=(datetime.now(timezone.utc)-timedelta(seconds=rule['cooldown'])).isoformat(timespec='seconds')
        recent=con.execute("SELECT 1 FROM zabbix_events WHERE rule_id=? AND run_id IS NOT NULL AND received_at>? LIMIT 1",(rule_id,cutoff)).fetchone()
        active=con.execute("SELECT 1 FROM runs WHERE job_id=? AND status IN ('queued','running','cancelling') LIMIT 1",(job['id'],)).fetchone()
        run_id=None
        status='suppressed' if recent or active else 'queued'
        if status=='queued':
            variables=json.dumps({'zabbix_event_id':event,'zabbix_trigger_id':trigger})
            cur=con.execute('INSERT INTO runs(job_id,job_name,steps_snapshot,variables_json,notification_json,trigger,requested_by,queued_at,status) VALUES (?,?,?,?,?,?,?,?,?)',(job['id'],job['name'],job['steps_json'],variables,job['notification_json'],'zabbix','zabbix',db.now(),'queued'))
            run_id=cur.lastrowid
        con.execute('INSERT INTO zabbix_events(rule_id,event_id,received_at,run_id,status) VALUES (?,?,?,?,?)',(rule_id,event,db.now(),run_id,status))
        return {'status':status,'run_id':run_id}

def events():
    with db.session() as con:
        return [dict(r) for r in con.execute('SELECT * FROM zabbix_events ORDER BY received_at DESC LIMIT 100')]

def rotate(rule_id):
    token=secrets.token_urlsafe(32)
    with db.session() as con:
        cur=con.execute('UPDATE zabbix_rules SET token_hash=? WHERE id=?',(security.sha(token),rule_id))
        if not cur.rowcount: raise HookError('Règle introuvable',404)
    return token
