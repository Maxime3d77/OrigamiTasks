"""Transactional audit of direct ACL changes; no workflow commands or secrets."""
import json
from . import db,security

def record(con,scope,target,actor,before,after):
    a=security.effective_acl(before)
    b=security.effective_acl(after)
    changes={}
    for key in a:
        added=sorted(set(b[key])-set(a[key]))
        removed=sorted(set(a[key])-set(b[key]))
        if added or removed: changes[key]={'added':added,'removed':removed}
    if changes:
        con.execute('INSERT INTO permission_history(scope,target,actor,created_at,changes_json) VALUES (?,?,?,?,?)',(scope,str(target),actor,db.now(),json.dumps(changes,ensure_ascii=False)))
    return changes
