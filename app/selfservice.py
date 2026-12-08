"""Admin-approved self-service forms. Never accept commands or arbitrary variables."""
import copy
import hashlib
import json
import re
from . import db

class FormError(ValueError):
    pass

MODES={'execute','check','syntax_check','list_hosts'}
BINDINGS={'ansible_limit':'ansible','ansible_mode':'ansible','ssh_host':'ssh','ssh_service':'ssh'}
KEY=re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,39}')
HOST=re.compile(r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}')
UNIT=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.@-]{0,100}')


def revision(job):
    payload={k:job[k] for k in ('steps_json','notification_json') if k in job}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def allowed(form,user):
    if user['role']=='admin':
        return True
    return (user['username'].casefold() in form['users'] or
            bool(set(form['groups']) & {g.casefold() for g in user.get('groups_json',[])}))


def _names(values):
    if not isinstance(values,list) or len(values)>100 or any(not isinstance(x,str) or not x.strip() or len(x)>120 for x in values):
        raise FormError('Liste de droits invalide')
    return sorted({x.strip().casefold() for x in values})


def valid_manual_host(value):
    return isinstance(value,str) and bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,149}',value)) and '..' not in value and value.lower() not in ('all','ungrouped','localhost')


def normalize(payload,job):
    if not isinstance(payload,dict) or set(payload)-{'job_id','name','description','enabled','users','groups','show_logs','require_reason','fields'}:
        raise FormError('Configuration de formulaire inconnue')
    name=payload.get('name','')
    desc=payload.get('description','')
    if not isinstance(name,str) or not name.strip() or len(name)>120 or not isinstance(desc,str) or len(desc)>2000:
        raise FormError('Nom ou description invalide')
    flags={}
    for key in ('enabled','show_logs','require_reason'):
        val=payload.get(key,False)
        if type(val) is not bool: raise FormError('Option invalide : '+key)
        flags[key]=val
    fields=payload.get('fields')
    if not isinstance(fields,list) or not 1<=len(fields)<=20:
        raise FormError('Configurer de 1 à 20 champs')
    steps={s['id']:s for s in job['steps_json']}
    result=[]; names=set(); targets=set()
    for item in fields:
        if not isinstance(item,dict) or set(item)-{'key','label','step_id','binding','choices','default','source'}:
            raise FormError('Champ inconnu')
        key=item.get('key',''); label=item.get('label',''); sid=item.get('step_id'); binding=item.get('binding')
        if not isinstance(key,str) or not KEY.fullmatch(key) or key in names or not isinstance(label,str) or not label.strip() or len(label)>120:
            raise FormError('Nom technique unique et libellé obligatoires')
        if not isinstance(sid,str) or not isinstance(binding,str) or binding not in BINDINGS or sid not in steps or steps[sid]['type']!=BINDINGS[binding] or (sid,binding) in targets:
            raise FormError('Liaison de champ invalide ou dupliquée')
        cfg=steps[sid]['config']
        if binding=='ssh_host' and (cfg.get('connection_mode')!='manual' or cfg.get('ssh_server_id')):
            raise FormError('Cible SSH : choisir une configuration réseau manuelle dans le workflow')
        if binding=='ssh_service':
            token='{{ var.'+key+' }}'
            if cfg.get('platform')=='windows' or cfg.get('script','').strip() not in ('systemctl restart '+token,'sudo -n systemctl restart '+token):
                raise FormError('Service SSH : utiliser exactement systemctl restart '+token+' ou sudo -n systemctl restart '+token)
        source=item.get('source','fixed')
        if source not in ('fixed','manual') or (source=='manual' and binding!='ansible_limit'):
            raise FormError('Source de valeurs invalide')
        choices=item.get('choices',[])
        if source=='manual' and choices:
            raise FormError('Saisie manuelle : ne pas renseigner de liste fixe')
        if not isinstance(choices,list) or not (0 if source=='manual' else 1)<=len(choices)<=500 or any(not isinstance(v,str) or len(v)>253 for v in choices):
            raise FormError('Valeurs autorisées : renseigner de 1 à 500 choix pour '+label)
        choices=list(dict.fromkeys(choices))
        for value in choices:
            if binding=='ansible_mode':
                valid=value in MODES
            elif binding=='ssh_service':
                valid=bool(UNIT.fullmatch(value)) and '..' not in value
            else:
                valid=bool(HOST.fullmatch(value)) and '..' not in value and value.casefold() not in ('all','ungrouped','localhost')
            if not valid: raise FormError('Choix invalide pour '+label)
        default=item.get('default','')
        if not isinstance(default,str) or (default and (not valid_manual_host(default) if source=='manual' else default not in choices)):
            raise FormError('Valeur par défaut hors liste')
        names.add(key);targets.add((sid,binding))
        result.append(dict(key=key,label=label.strip(),step_id=sid,binding=binding,choices=choices,default=default,source=source))
    # Every form-bound Ansible target is a required explicit host selection.
    return dict(name=name.strip(),description=desc,users=_names(payload.get('users',[])),groups=_names(payload.get('groups',[])),fields=result,**flags)


def public(form):
    return {k:form[k] for k in ('name','description','require_reason','show_logs')} | {
        'fields':[dict({k:f[k] for k in ('key','label','choices','default','binding')},source=f.get('source','fixed')) for f in form['fields']]}


def snapshot(form,job,payload):
    if not isinstance(payload,dict) or set(payload)-{'inputs','reason'}:
        raise FormError('Paramètres de demande inconnus')
    inputs=payload.get('inputs')
    if not isinstance(inputs,dict) or set(inputs)!={f['key'] for f in form['fields']}:
        raise FormError('Renseigner tous les champs du formulaire')
    reason=payload.get('reason','')
    if not isinstance(reason,str) or len(reason)>500 or (form['require_reason'] and not reason.strip()):
        raise FormError('Motif obligatoire ou trop long (500 caractères maximum)')
    steps=copy.deepcopy(job['steps_json'])
    by_id={s['id']:s for s in steps}
    for field in form['fields']:
        key=field['key']; value=inputs[key]
        manual=field.get('source','fixed')=='manual'
        if manual:
            if not valid_manual_host(value):
                raise FormError('Saisir un seul nom d’hôte Ansible, sans groupe ni option : '+field['label'])
        elif not isinstance(value,str) or value not in field['choices']:
            raise FormError('Valeur non autorisée : '+field['label'])
        cfg=by_id[field['step_id']]['config']
        binding=field['binding']
        if binding=='ansible_limit':
            cfg['limit']=value
            if manual: by_id[field['step_id']]['portal_manual_host']=value
        elif binding=='ansible_mode':
            for mode in MODES-{'execute'}: cfg[mode]=value==mode
        elif binding=='ssh_host':
            cfg['host']=value
        elif binding=='ssh_service':
            cfg['script']=cfg['script'].replace('{{ var.'+key+' }}',value)
    # Only Matrix message fields get form substitutions, not executable scripts,
    # credentials, URLs, conditions or any other arbitrary configuration.
    for step in steps:
        if step['type']=='matrix':
            message=step['config'].get('message')
            if isinstance(message,str):
                step['config']['message']=re.sub(r'\{\{\s*var\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}',lambda m:inputs.get(m.group(1),m.group(0)),message)
    return steps,inputs,reason.strip()


def owned(con,run_id,user):
    if not user.get('id'): return None
    return con.execute('SELECT p.* FROM portal_requests p JOIN runs r ON r.id=p.run_id WHERE p.run_id=? AND p.owner_id=? AND r.requested_by=?',(run_id,user['id'],user['username'])).fetchone()


def can_view_log(con,run_id,user):
    request=owned(con,run_id,user)
    if not request or not request['logs_allowed'] or not request['form_id']: return False
    row=con.execute('SELECT definition_json FROM portal_forms WHERE id=?',(request['form_id'],)).fetchone()
    if not row: return False
    form=json.loads(row['definition_json'])
    return form['enabled'] and form['show_logs'] and allowed(form,user)
