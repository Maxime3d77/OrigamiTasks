"""Single agent: Standard workflows and optional Proxmox inventory role.

Legacy PRA fields stored in existing databases are ignored, never activated.
"""
import json
from fastapi import HTTPException
from . import db

DEFAULT = {"standard": True, "proxmox": False}
REPORTED = {"standard", "proxmox"}
STATUSES = {"ready", "configured", "disabled", "stale", "not_installed", "unsupported", "error"}


def parse(value):
    if not value:
        return dict(DEFAULT)
    try:
        result = json.loads(value) if isinstance(value, str) else dict(value)
    except (ValueError, TypeError):
        return dict(DEFAULT)
    if not isinstance(result, dict):
        return dict(DEFAULT)
    return {key: bool(result.get(key, DEFAULT[key])) for key in DEFAULT}


def set_modules(agent_id, payload):
    if (not isinstance(payload, dict) or set(payload) != set(DEFAULT)
            or any(type(v) is not bool for v in payload.values())
            or payload["standard"] is not True):
        raise HTTPException(422, "Modules invalides : Standard obligatoire, Proxmox facultatif ; PRA retiré")
    with db.session() as con:
        con.execute("BEGIN IMMEDIATE")
        agent = con.execute(
            "SELECT id,platform,enrolled,revoked,uninstalled_at,modules_json,modules_revision "
            "FROM agents WHERE id=?", (agent_id,)
        ).fetchone()
        if not agent or agent["revoked"] or agent["uninstalled_at"]:
            raise HTTPException(404, "Agent absent, révoqué ou désinstallé")
        if not agent["enrolled"]:
            raise HTTPException(422, "Attendre l'enrôlement avant d'activer les modules")
        if agent["platform"] != "linux" and payload["proxmox"]:
            raise HTTPException(422, "Le rôle Proxmox est réservé aux agents Linux")
        old = parse(agent["modules_json"])
        revision = agent["modules_revision"]
        if old != payload:
            revision += 1
            con.execute(
                "UPDATE agents SET modules_json=?,modules_revision=? WHERE id=?",
                (json.dumps(payload,separators=(",",":"),sort_keys=True),revision,agent_id)
            )
    return {"agent_id":agent_id,"modules":payload,"revision":revision,
            "status":"pending_agent_ack" if old != payload else "unchanged"}


def bundle(agent_id, con=None):
    if con is None:
        with db.session() as session:
            return bundle(agent_id, session)
    agent = con.execute(
        "SELECT modules_json,modules_revision,platform FROM agents WHERE id=?",
        (agent_id,)
    ).fetchone()
    if not agent:
        raise HTTPException(404, "Agent introuvable")
    return {"modules":parse(agent["modules_json"]),
            "modules_revision":int(agent["modules_revision"])}


def report(agent_id, body, con):
    if "modules_applied_revision" not in body and "modules_status" not in body:
        return
    revision = body.get("modules_applied_revision")
    statuses = body.get("modules_status")
    if type(revision) is not int or revision < 0 or not isinstance(statuses, dict):
        raise HTTPException(422, "Statut des modules invalide")
    # Ignore all obsolete PRA-only heartbeat entries. Validate surviving roles.
    statuses = {k:v for k,v in statuses.items() if k in REPORTED}
    if any(type(value) is not str or value not in STATUSES for value in statuses.values()):
        raise HTTPException(422, "Statut des modules invalide")
    current = con.execute(
        "SELECT modules_revision,modules_applied_revision FROM agents WHERE id=?",
        (agent_id,)
    ).fetchone()
    if revision > current["modules_revision"] or revision < current["modules_applied_revision"]:
        raise HTTPException(422, "Version de politique des modules incohérente")
    con.execute(
        "UPDATE agents SET modules_applied_revision=?,modules_reported_json=? WHERE id=?",
        (revision,json.dumps(statuses,separators=(",",":")),agent_id)
    )


def describe(agent):
    row = dict(agent)
    row["modules"] = parse(row.pop("modules_json",None))
    try:
        statuses = json.loads(row.pop("modules_reported_json","{}") or "{}")
        row["modules_status"] = {k:v for k,v in statuses.items() if k in REPORTED}
    except (ValueError,TypeError):
        row["modules_status"] = {}
    row["modules_in_sync"] = (
        row.get("modules_applied_revision",0)==row.get("modules_revision",1)
        and row.get("status")=="online"
    )
    return row
