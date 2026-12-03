"""Durable, loop-safe workflow dependency triggers.

A successful or failed run can queue a dependent workflow. Triggers are
persisted in the same SQLite transaction as the parent run completion.
This is event chaining, not a polling based dependency or a parallel DAG.
"""
import json

from . import db

MAX_CHAIN_DEPTH = 32
RESULTS = frozenset({"success", "failed"})


class DependencyError(ValueError):
    pass


def settings(schedule):
    """Return (source_job_id, target_status) for strict dependency schedules."""
    if not isinstance(schedule, dict) or schedule.get("mode") != "dependency":
        return None
    source = schedule.get("source_job_id")
    status = schedule.get("on_status")
    if type(source) is not int or source < 1:
        raise DependencyError("Sélectionner un workflow source valide")
    if type(status) is not str or status not in RESULTS:
        raise DependencyError("Choisir le résultat attendu : réussite ou échec")
    return source, status


def validate(con, schedule, *, job_id=None):
    """Validate dependency source and reject self-links/indirect cycles.

    Must run within the job create/update writer transaction to prevent races.
    """
    parsed = settings(schedule)
    if parsed is None:
        return
    source_id, _ = parsed
    if job_id is not None and source_id == job_id:
        raise DependencyError("Un workflow ne peut pas se déclencher lui-même")
    seen = set()
    current_id = source_id
    for _ in range(MAX_CHAIN_DEPTH):
        if current_id in seen:
            raise DependencyError("Cycle de dépendances déjà présent")
        seen.add(current_id)
        if current_id == job_id:
            raise DependencyError("Boucle de dépendances entre workflows")
        upstream = con.execute(
            "SELECT schedule_json FROM jobs WHERE id=?", (current_id,)
        ).fetchone()
        if upstream is None:
            raise DependencyError("Workflow source inexistant ou supprimé")
        try:
            parent = settings(json.loads(upstream["schedule_json"] or "{}"))
        except (ValueError, TypeError, json.JSONDecodeError):
            raise DependencyError("Planification du workflow source illisible") from None
        if parent is None:
            return
        current_id = parent[0]
    raise DependencyError("Chaîne limitée à 32 dépendances")


def dependent_jobs(con, source_job_id):
    """Find enabled dependent jobs; no propagation of parent variables/secrets."""
    for job in con.execute(
        "SELECT id,name,steps_json,notification_json,schedule_json FROM jobs "
        "WHERE enabled=1"
    ).fetchall():
        try:
            dep = settings(json.loads(job["schedule_json"] or "{}"))
        except (ValueError, TypeError, json.JSONDecodeError):
            continue
        if dep and dep[0] == source_job_id:
            yield job, dep[1]


def run_depth(con, source_run_id):
    """Follow committed immutable run relationships, not user-supplied variables."""
    seen = set()
    depth = 0
    run_id = source_run_id
    while run_id is not None:
        if run_id in seen or depth >= MAX_CHAIN_DEPTH:
            return None
        seen.add(run_id)
        row = con.execute(
            "SELECT source_run_id FROM runs WHERE id=?", (run_id,)
        ).fetchone()
        if not row:
            return None
        depth += 1
        run_id = row["source_run_id"]
    return depth


def enqueue_followups(con, *, source_run_id, source_job_id, status):
    """Call from transaction committing the upstream run's terminal status.

    INSERT OR IGNORE and UNIQUE(job_id, source_run_id) protect against duplicate
    delivery after retries or concurrent run completion handling.
    """
    if status not in RESULTS or source_job_id is None:
        return 0
    depth = run_depth(con, source_run_id)
    if depth is None or depth >= MAX_CHAIN_DEPTH:
        return 0
    count = 0
    for job, expected in dependent_jobs(con, source_job_id):
        if status != expected:
            continue
        # A stale/corrupt legacy cycle must not perpetuate. Validate the
        # current chain at trigger time, not only when job is saved.
        try:
            validate(con, json.loads(job["schedule_json"]), job_id=job["id"])
        except (DependencyError, ValueError, TypeError):
            continue
        variables = json.dumps({
            "dependency_source_job_id": source_job_id,
            "dependency_source_run_id": source_run_id,
            "dependency_source_status": status,
        }, ensure_ascii=False)
        cursor = con.execute(
            "INSERT OR IGNORE INTO runs "
            "(job_id,job_name,steps_snapshot,variables_json,notification_json,"
            "trigger,requested_by,queued_at,status,source_run_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (job["id"], job["name"], job["steps_json"], variables,
             job["notification_json"], "dependency", "scheduler",
             db.now(), "queued", source_run_id)
        )
        count += cursor.rowcount
    return count


def referenced_by(con, source_job_id):
    """Prevent orphaning any downstream configuration when deleting a job."""
    result = []
    for job in con.execute(
        "SELECT id,name,schedule_json FROM jobs WHERE id!=?", (source_job_id,)
    ).fetchall():
        try:
            dep = settings(json.loads(job["schedule_json"] or "{}"))
        except (ValueError, TypeError, json.JSONDecodeError):
            continue
        if dep and dep[0] == source_job_id:
            result.append(dict(job))
    return result
