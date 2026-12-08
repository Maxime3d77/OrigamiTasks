"""Independent local identities and namespaced local permission groups."""
import json
import re
from . import db

PREFIX='local:'
ROLES=('viewer','operator','admin')


class AccountError(ValueError):
    def __init__(self,message,status=422):
        super().__init__(message)
        self.status=status


def effective_groups(con,user):
    base=[g for g in json.loads(user['groups_json'] or '[]') if isinstance(g,str) and not g.casefold().startswith(PREFIX)]
    local=[PREFIX+r['name'] for r in con.execute(
        'SELECT g.name FROM local_groups g JOIN local_group_members m ON m.group_id=g.id WHERE m.user_id=? AND g.enabled=1 ORDER BY g.name',
        (user['id'],))]
    return sorted(set(base+local))


def present(con,row):
    item={k:row[k] for k in ('id','username','display_name','source','role','created_at','enabled','last_login_at')}
    item['groups_json']=effective_groups(con,row)
    return item


def _text(payload,key,maximum,minimum=0):
    value=payload.get(key,'')
    if not isinstance(value,str) or not minimum<=len(value.strip())<=maximum:
        raise AccountError('Champ invalide : '+key)
    return value.strip()


def _slug(payload,key):
    value=_text(payload,key,64,1).lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,63}',value):
        raise AccountError('Utiliser lettres, chiffres, point, tiret ou underscore')
    return value


def _flag(payload,key,default):
    value=payload.get(key,default)
    if type(value) is not bool: raise AccountError('Option invalide : '+key)
    return value


def _password(payload,required):
    from .security import ph
    value=payload.get('password','')
    if not isinstance(value,str) or (value and not 12<=len(value)<=256) or (required and not value) or (value and not value.strip()):
        raise AccountError('Mot de passe de 12 à 256 caractères requis')
    return ph.hash(value) if value else None


def _audit(con,actor,action,target,detail=''):
    con.execute('INSERT INTO audit (actor,action,target,detail,created_at) VALUES (?,?,?,?,?)',
                (actor,action,str(target),detail,db.now()))


def save_user(payload,actor,user_id=None):
    if set(payload)-{'username','display_name','role','enabled','password'}:
        raise AccountError('Paramètres inconnus')
    name=_text(payload,'display_name',120,1)
    role=payload.get('role')
    if role not in ROLES: raise AccountError('Rôle invalide')
    password=_password(payload,user_id is None)
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if user_id is None:
            username=_slug(payload,'username')
            enabled=_flag(payload,'enabled',True)
            if con.execute('SELECT 1 FROM users WHERE lower(username)=?',(username,)).fetchone():
                raise AccountError('Identifiant déjà utilisé (local ou LDAP)',409)
            user_id=con.execute('INSERT INTO users (username,display_name,password_hash,source,role,groups_json,created_at,enabled) VALUES (?,?,?,?,?,?,?,?)',
                                (username,name,password,'local',role,'[]',db.now(),int(enabled))).lastrowid
            action='user.local.create'
        else:
            row=con.execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone()
            if not row: raise AccountError('Compte introuvable',404)
            if row['source']!='local': raise AccountError('Compte LDAP : modifier les droits dans l’annuaire',403)
            if 'username' in payload and payload['username']!=row['username']:
                raise AccountError('Identifiant non modifiable')
            enabled=_flag(payload,'enabled',bool(row['enabled']))
            if not enabled or role!='admin':
                if row['id']==actor['id']: raise AccountError('Impossible de retirer votre propre accès administrateur',409)
                if row['enabled'] and row['role']=='admin' and not con.execute(
                    "SELECT 1 FROM users WHERE id!=? AND source='local' AND role='admin' AND enabled=1 AND password_hash IS NOT NULL",(user_id,)).fetchone():
                    raise AccountError('Conserver au moins un administrateur local actif',409)
            con.execute('UPDATE users SET display_name=?,role=?,enabled=?,password_hash=COALESCE(?,password_hash) WHERE id=?',
                        (name,role,int(enabled),password,user_id))
            if password or not enabled or role!=row['role']:
                con.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))
            action='user.local.update'
        _audit(con,actor['username'],action,user_id,'Rôle : '+role+' ; '+('actif' if enabled else 'désactivé')+(' ; mot de passe défini' if password else ''))
    return user_id


def group_list(con):
    return [dict(g,members=[r['user_id'] for r in con.execute('SELECT user_id FROM local_group_members WHERE group_id=? ORDER BY user_id',(g['id'],))])
            for g in con.execute('SELECT * FROM local_groups ORDER BY name')]


def save_group(payload,actor,group_id=None):
    if set(payload)-{'name','description','enabled','members'}:
        raise AccountError('Paramètres inconnus')
    name=_slug(payload,'name')
    description=_text(payload,'description',500)
    enabled=_flag(payload,'enabled',True)
    members=payload.get('members',[])
    if not isinstance(members,list) or len(members)>5000 or any(type(i) is not int or i<1 for i in members):
        raise AccountError('Liste de membres invalide')
    members=sorted(set(members))
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        existing={r['id'] for r in con.execute('SELECT id FROM users')}
        if not set(members)<=existing: raise AccountError('Utilisateur introuvable')
        if group_id is None:
            if con.execute('SELECT 1 FROM local_groups WHERE name=?',(name,)).fetchone():
                raise AccountError('Ce groupe existe déjà, même désactivé',409)
            group_id=con.execute('INSERT INTO local_groups(name,description,enabled,created_at) VALUES (?,?,?,?)',(name,description,int(enabled),db.now())).lastrowid
            action='user.group.create'
        else:
            row=con.execute('SELECT name FROM local_groups WHERE id=?',(group_id,)).fetchone()
            if not row: raise AccountError('Groupe introuvable',404)
            if row['name']!=name: raise AccountError('Nom technique non modifiable : il est utilisé dans les autorisations')
            con.execute('UPDATE local_groups SET description=?,enabled=? WHERE id=?',(description,int(enabled),group_id))
            action='user.group.update'
        con.execute('DELETE FROM local_group_members WHERE group_id=?',(group_id,))
        con.executemany('INSERT INTO local_group_members(group_id,user_id) VALUES (?,?)',[(group_id,i) for i in members])
        _audit(con,actor['username'],action,group_id,PREFIX+name+' ; '+str(len(members))+' membre(s) ; '+('actif' if enabled else 'désactivé'))
    return group_id
