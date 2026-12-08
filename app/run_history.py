"""Reversible history cleanup; preserve run IDs, logs and dependency lineage."""
TERMINAL=('success','failed','interrupted','cancelled')
GROUPS={'errors':('failed','interrupted'),'active':('running','queued','cancelling')}


def filters(status='',trigger='',q='',archive='current'):
    if archive not in ('current','archived','all'):
        raise ValueError('Filtre archives invalide')
    where=[]; params=[]
    if archive!='all':
        where.append('archived_at IS '+('NOT NULL' if archive=='archived' else 'NULL'))
    if status:
        values=GROUPS.get(status,(status,))
        where.append('status IN ('+','.join('?' for _ in values)+')')
        params.extend(values)
    if trigger:
        where.append('trigger = ?');params.append(trigger)
    if q.strip():
        where.append("instr(lower(coalesce(job_name,'') || ' ' || coalesce(requested_by,'') || ' #' || id),lower(?)) > 0")
        params.append(q.strip())
    return where,params


def cleanup_scope(payload):
    if set(payload)-{'action','status','trigger','q','preview','max_id','expected_count'}:
        raise ValueError('Paramètres inconnus')
    action=payload.get('action')
    if action not in ('archive','restore'):
        raise ValueError('Action invalide')
    status,trigger,q=(payload.get(k,'') for k in ('status','trigger','q'))
    if any(not isinstance(v,str) or len(v)>n for v,n in ((status,40),(trigger,40),(q,200))):
        raise ValueError('Filtre invalide')
    if status not in ('','errors',*TERMINAL):
        raise ValueError('Seules les exécutions terminées peuvent être archivées ou restaurées')
    where,params=filters(status,trigger,q,'current' if action=='archive' else 'archived')
    where.append('status IN ('+','.join('?' for _ in TERMINAL)+')')
    params.extend(TERMINAL)
    return action,where,params
