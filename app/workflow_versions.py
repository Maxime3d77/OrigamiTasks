"""Immutable workflow snapshots; ACLs are deliberately not restored."""
import json
from . import db

FIELDS=('name','description','folder','tags_json','steps_json','schedule_json','notification_json','enabled')

def snapshot(job):
    return {k:job[k] for k in FIELDS}

def record(con,job,actor,comment=''):
    data=json.dumps(snapshot(job),sort_keys=True,ensure_ascii=False)
    previous=con.execute('SELECT revision,snapshot FROM workflow_versions WHERE job_id=? ORDER BY revision DESC LIMIT 1',(job['id'],)).fetchone()
    if previous and previous['snapshot']==data:
        return previous['revision']
    revision=previous['revision']+1 if previous else 1
    con.execute('INSERT INTO workflow_versions(job_id,revision,snapshot,actor,comment,created_at) VALUES (?,?,?,?,?,?)',
                (job['id'],revision,data,actor,comment,db.now()))
    return revision
