"""SQLite persistence, initialized once and used with per-thread connections."""
import sqlite3
import json
from datetime import datetime, timezone
from contextlib import contextmanager
from . import config


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def connect():
    config.DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(config.DB, timeout=30, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA busy_timeout=30000')
    db.execute('PRAGMA foreign_keys=ON')
    return db


@contextmanager
def session():
    con = connect()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def obj(row, *json_fields):
    if not row:
        return None
    item = dict(row)
    for field in json_fields:
        if field in item:
            item[field] = json.loads(item[field] or '[]')
    return item


SCHEMA = '''
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
 password_hash TEXT, source TEXT NOT NULL DEFAULT 'local', role TEXT NOT NULL,
 groups_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS local_groups (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
 description TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS local_group_members (
 group_id INTEGER NOT NULL REFERENCES local_groups(id) ON DELETE CASCADE,
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 PRIMARY KEY(group_id,user_id)
);
CREATE INDEX IF NOT EXISTS idx_local_members_user ON local_group_members(user_id);
CREATE TABLE IF NOT EXISTS sessions (
 sid_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 csrf_hash TEXT NOT NULL, expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
 folder TEXT NOT NULL DEFAULT 'Général', tags_json TEXT NOT NULL DEFAULT '[]',
 acl_json TEXT NOT NULL DEFAULT '{}', steps_json TEXT NOT NULL DEFAULT '[]',
 schedule_json TEXT NOT NULL DEFAULT '{}', notification_json TEXT NOT NULL DEFAULT '{}',
 enabled INTEGER NOT NULL DEFAULT 1,
 next_run_at TEXT, created_by TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS execution_settings (
 id INTEGER PRIMARY KEY CHECK(id=1), max_parallel INTEGER NOT NULL,
 prevent_overlap INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS execution_policies (
 job_id INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
 priority INTEGER NOT NULL DEFAULT 0, resource TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS workflow_versions (
 job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
 revision INTEGER NOT NULL, snapshot TEXT NOT NULL, actor TEXT NOT NULL,
 comment TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
 PRIMARY KEY(job_id,revision)
);
CREATE TABLE IF NOT EXISTS permission_history (
 id INTEGER PRIMARY KEY, scope TEXT NOT NULL, target TEXT NOT NULL,
 actor TEXT NOT NULL, created_at TEXT NOT NULL, changes_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS folder_permissions (
 path TEXT PRIMARY KEY, acl_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS workflow_folders (
 id INTEGER PRIMARY KEY,
 path TEXT NOT NULL UNIQUE,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS webhooks (
 job_id INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
 token_hash TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_settings (
 id INTEGER PRIMARY KEY CHECK(id=1),
 controller_url TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sso_settings (
 id INTEGER PRIMARY KEY CHECK(id=1), encrypted_config TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sso_pending (
 state_hash TEXT PRIMARY KEY, browser_hash TEXT NOT NULL, encrypted_flow TEXT NOT NULL,
 expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sso_identities (
 issuer TEXT NOT NULL, subject TEXT NOT NULL, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
 PRIMARY KEY(issuer,subject)
);
CREATE TABLE IF NOT EXISTS ldap_settings (
 id INTEGER PRIMARY KEY CHECK(id=1), encrypted_config TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS credentials (
 id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, kind TEXT NOT NULL,
 encrypted_payload TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ssh_server_groups (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
 description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ssh_servers (
 id INTEGER PRIMARY KEY, fqdn TEXT NOT NULL COLLATE NOCASE UNIQUE,
 port INTEGER NOT NULL DEFAULT 22 CHECK(port BETWEEN 1 AND 65535),
 label TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ssh_server_group_members (
 group_id INTEGER NOT NULL REFERENCES ssh_server_groups(id) ON DELETE CASCADE,
 server_id INTEGER NOT NULL REFERENCES ssh_servers(id) ON DELETE CASCADE,
 PRIMARY KEY (group_id,server_id)
);
CREATE INDEX IF NOT EXISTS idx_ssh_server_members ON ssh_server_group_members(server_id);
CREATE TABLE IF NOT EXISTS datacenters (
 id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, url TEXT NOT NULL,
 credential_id INTEGER NOT NULL REFERENCES credentials(id),
 kind TEXT NOT NULL DEFAULT 'cluster', ca_cert TEXT NOT NULL DEFAULT '',
 skip_tls_verification INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proxmox_ssh_groups (
 datacenter_id INTEGER PRIMARY KEY REFERENCES datacenters(id) ON DELETE CASCADE,
 group_id INTEGER NOT NULL UNIQUE REFERENCES ssh_server_groups(id) ON DELETE CASCADE,
 domain_suffix TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proxmox_ssh_nodes (
 datacenter_id INTEGER NOT NULL REFERENCES datacenters(id) ON DELETE CASCADE,
 server_id INTEGER NOT NULL REFERENCES ssh_servers(id) ON DELETE CASCADE,
 node_name TEXT NOT NULL,
 PRIMARY KEY(datacenter_id,server_id),
 UNIQUE(datacenter_id,node_name)
);
CREATE TABLE IF NOT EXISTS runs (
 id INTEGER PRIMARY KEY, job_id INTEGER REFERENCES jobs(id) ON DELETE SET NULL,
 job_name TEXT NOT NULL, steps_snapshot TEXT NOT NULL, variables_json TEXT NOT NULL DEFAULT '{}',
 notification_json TEXT NOT NULL DEFAULT '{}', notification_status TEXT NOT NULL DEFAULT '',
 notification_error TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'queued',
 trigger TEXT NOT NULL, requested_by TEXT NOT NULL, queued_at TEXT NOT NULL,
 started_at TEXT, finished_at TEXT, error TEXT NOT NULL DEFAULT '',
 source_run_id INTEGER REFERENCES runs(id),
 archived_at TEXT
);
CREATE TABLE IF NOT EXISTS portal_forms (
 id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
 definition_json TEXT NOT NULL, revision TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS portal_requests (
 run_id INTEGER PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
 form_id INTEGER REFERENCES portal_forms(id) ON DELETE SET NULL,
 owner_id INTEGER NOT NULL, form_name TEXT NOT NULL,
 inputs_json TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
 logs_allowed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_portal_owner ON portal_requests(owner_id,run_id);
CREATE TABLE IF NOT EXISTS step_runs (
 id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
 step_id TEXT NOT NULL, name TEXT NOT NULL, type TEXT NOT NULL,
 status TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 1, exit_code INTEGER,
 output TEXT NOT NULL DEFAULT '', started_at TEXT NOT NULL, finished_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
 target TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS zabbix_rules (
 id INTEGER PRIMARY KEY AUTOINCREMENT, trigger_id TEXT NOT NULL UNIQUE,
 job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
 enabled INTEGER NOT NULL DEFAULT 0, cooldown INTEGER NOT NULL DEFAULT 900,
 token_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS zabbix_events (
 rule_id INTEGER NOT NULL REFERENCES zabbix_rules(id) ON DELETE CASCADE,
 event_id TEXT NOT NULL, received_at TEXT NOT NULL,
 run_id INTEGER REFERENCES runs(id), status TEXT NOT NULL,
 PRIMARY KEY(rule_id,event_id)
);
CREATE TABLE IF NOT EXISTS backup_schedule (
 id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL DEFAULT 0,
 local_time TEXT NOT NULL DEFAULT '02:00', timezone TEXT NOT NULL DEFAULT 'Europe/Paris',
 retention INTEGER NOT NULL DEFAULT 30, next_at TEXT, last_at TEXT,
 last_status TEXT NOT NULL DEFAULT '', last_message TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS backup_sftp (
 id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL DEFAULT 0,
 credential_id INTEGER REFERENCES credentials(id) ON DELETE SET NULL,
 remote_path TEXT NOT NULL DEFAULT '/backups', revision INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS backup_sftp_copies (
 archive TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'queued',
 message TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL, revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS backup_alerts (
 id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL DEFAULT 0,
 credential_id INTEGER REFERENCES credentials(id) ON DELETE SET NULL,
 room_id TEXT NOT NULL DEFAULT '', on_success INTEGER NOT NULL DEFAULT 0,
 last_status TEXT NOT NULL DEFAULT '', last_message TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS backup_alert_delivery (
 event_key TEXT PRIMARY KEY, status TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS backup_external (
 id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS backup_copies (
 archive TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'queued',
 message TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS backup_events (
 id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, trigger TEXT NOT NULL,
 status TEXT NOT NULL, archive TEXT NOT NULL DEFAULT '', message TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS update_channel (
 id INTEGER PRIMARY KEY CHECK(id=1), branch TEXT NOT NULL CHECK(branch IN ('main','dev'))
);
CREATE TABLE IF NOT EXISTS updates (
 id INTEGER PRIMARY KEY, action TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
 actor TEXT NOT NULL, message TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
 finished_at TEXT
);
CREATE TABLE IF NOT EXISTS agents (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, platform TEXT NOT NULL,
 group_name TEXT NOT NULL DEFAULT 'default', hostname TEXT NOT NULL DEFAULT '',
 version TEXT NOT NULL DEFAULT '', enroll_hash TEXT, enroll_expires TEXT,
 token_hash TEXT, enrolled INTEGER NOT NULL DEFAULT 0,
 revoked INTEGER NOT NULL DEFAULT 0, last_seen TEXT,
 cpu_percent REAL, memory_mb REAL, uninstalled_at TEXT, installed_controller_url TEXT,
 modules_json TEXT NOT NULL DEFAULT '{"standard":true,"proxmox":false}',
 modules_revision INTEGER NOT NULL DEFAULT 1,
 modules_applied_revision INTEGER NOT NULL DEFAULT 0,
 modules_reported_json TEXT NOT NULL DEFAULT '{}',
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_deploy_batches (
 id INTEGER PRIMARY KEY, actor TEXT NOT NULL, platform TEXT NOT NULL,
 agent_group TEXT NOT NULL, total INTEGER NOT NULL, status TEXT NOT NULL,
 created_at TEXT NOT NULL, finished_at TEXT
);
CREATE TABLE IF NOT EXISTS agent_deploy_targets (
 id INTEGER PRIMARY KEY, batch_id INTEGER NOT NULL REFERENCES agent_deploy_batches(id),
 host TEXT NOT NULL, port INTEGER NOT NULL, server_id INTEGER,
 credential_id INTEGER NOT NULL, status TEXT NOT NULL,
 agent_id INTEGER, error TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_deploy_queue ON agent_deploy_targets(status,id);
CREATE TABLE IF NOT EXISTS agent_update_jobs (
 id INTEGER PRIMARY KEY,
 agent_id INTEGER NOT NULL REFERENCES agents(id),
 host TEXT NOT NULL, port INTEGER NOT NULL,
 platform TEXT NOT NULL,
 from_version TEXT NOT NULL, target_version TEXT NOT NULL,
 credential_id INTEGER NOT NULL, status TEXT NOT NULL,
 actor TEXT NOT NULL, error TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL, finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_update_queue ON agent_update_jobs(status,id);
CREATE TABLE IF NOT EXISTS agent_tasks (
 id INTEGER PRIMARY KEY, agent_id INTEGER NOT NULL REFERENCES agents(id),
 run_id INTEGER REFERENCES runs(id) ON DELETE SET NULL,
 step_id TEXT NOT NULL, action TEXT NOT NULL, payload_json TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'queued', timeout_seconds INTEGER NOT NULL,
 lease_hash TEXT, queued_at TEXT NOT NULL, claimed_at TEXT,
 completed_at TEXT, exit_code INTEGER, output TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_agent_tasks_queue ON agent_tasks(agent_id,status,id);
CREATE INDEX IF NOT EXISTS idx_agents_online ON agents(last_seen);
CREATE INDEX IF NOT EXISTS idx_runs_status ON runs(status, queued_at);
CREATE INDEX IF NOT EXISTS idx_runs_job ON runs(job_id, queued_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_next ON jobs(enabled, next_run_at);
'''


def initialize():
    config.TRANSFER_ROOT.mkdir(parents=True, exist_ok=True)
    with session() as con:
        con.executescript(SCHEMA)
        # Idempotent migration: preserve existing workflows and execution history.
        for table, column, definition in (
            ("jobs", "notification_json", "TEXT NOT NULL DEFAULT '{}'"),
            ("runs", "notification_json", "TEXT NOT NULL DEFAULT '{}'"),
            ("runs", "notification_status", "TEXT NOT NULL DEFAULT ''"),
            ("runs", "notification_error", "TEXT NOT NULL DEFAULT ''"),
            ("runs", "source_run_id", "INTEGER REFERENCES runs(id)"),
            ("runs", "archived_at", "TEXT"),
            ("runs", "resume_parent_id", "INTEGER REFERENCES runs(id)"),
            ("runs", "resume_context", "TEXT"),
            ("runs", "failure_checkpoint", "TEXT"),
            ("runs", "claimed_resource", "TEXT NOT NULL DEFAULT ''"),
            ("users", "enabled", "INTEGER NOT NULL DEFAULT 1"),
            ("users", "last_login_at", "TEXT"),
            ("sessions", "auth_method", "TEXT NOT NULL DEFAULT 'standard'"),
            ("datacenters", "kind", "TEXT NOT NULL DEFAULT 'cluster'"),
            ("datacenters", "ca_cert", "TEXT NOT NULL DEFAULT ''"),
            ("datacenters", "skip_tls_verification", "INTEGER NOT NULL DEFAULT 0"),
            ("agents", "cpu_percent", "REAL"),
            ("agents", "memory_mb", "REAL"),
            ("agents", "uninstalled_at", "TEXT"),
            ("agents", "installed_controller_url", "TEXT"),
            ("agents", "modules_json", "TEXT NOT NULL DEFAULT '{\"standard\":true,\"proxmox\":false}'"),
            ("agents", "modules_revision", "INTEGER NOT NULL DEFAULT 1"),
            ("agents", "modules_applied_revision", "INTEGER NOT NULL DEFAULT 0"),
            ("agents", "modules_reported_json", "TEXT NOT NULL DEFAULT '{}'"),
            ("agent_deploy_batches", "proxmox_datacenter_id", "INTEGER"),
            ("agent_deploy_batches", "proxmox_group_id", "INTEGER"),
            ("agent_deploy_batches", "enable_proxmox", "INTEGER NOT NULL DEFAULT 0"),
        ):
            existing = {row["name"] for row in con.execute("PRAGMA table_info("+table+")")}
            if column not in existing:
                con.execute("ALTER TABLE "+table+" ADD COLUMN "+column+" "+definition)
        con.execute("INSERT OR IGNORE INTO execution_settings(id,max_parallel) VALUES (1,?)",(max(1,min(config.WORKERS,8)),))
        con.execute("INSERT OR IGNORE INTO backup_schedule(id) VALUES (1)")
        con.execute("INSERT OR IGNORE INTO backup_external(id) VALUES (1)")
        con.execute("INSERT OR IGNORE INTO backup_alerts(id) VALUES (1)")
        con.execute("INSERT OR IGNORE INTO backup_sftp(id) VALUES (1)")
        con.execute("UPDATE backup_sftp_copies SET status='failed',message='Transfert interrompu ; relancer explicitement' WHERE status='running'")
        con.execute("UPDATE backup_schedule SET last_status='interrupted',last_message='Service redémarré pendant la sauvegarde' WHERE last_status='running'")
        # Seed existing workflows once, after schema migrations.
        from . import workflow_versions
        for row in con.execute('SELECT * FROM jobs WHERE NOT EXISTS (SELECT 1 FROM workflow_versions WHERE job_id=jobs.id)').fetchall():
            workflow_versions.record(con,obj(row,'tags_json','steps_json','schedule_json','notification_json'),
                                     row['created_by'],'Version initiale importée')
        # Recover historical successful sign-ins, never failed attempts or activity.
        con.execute("CREATE INDEX IF NOT EXISTS idx_audit_login_actor ON audit(actor,created_at) WHERE action='auth.login' AND target='login'")
        con.execute("""UPDATE users SET last_login_at=(
            SELECT MAX(a.created_at) FROM audit a
            WHERE a.actor=users.username AND a.action='auth.login'
            AND a.target='login' AND a.created_at>=users.created_at)
            WHERE last_login_at IS NULL""")
        # A parent run may trigger each child at most once across restarts.
        # Create this index AFTER upgrading pre-existing SQLite databases.
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_runs_dependency_source "
                    "ON runs(job_id,source_run_id) WHERE source_run_id IS NOT NULL")
        con.execute("CREATE INDEX IF NOT EXISTS idx_runs_archive_status ON runs(archived_at,status,id)")
        con.execute("INSERT OR IGNORE INTO workflow_folders (path,created_at) VALUES ('Général',?)", (now(),))
        # Never silently replay a claimed remote action after a server restart.
        con.execute("UPDATE agent_tasks SET status='interrupted', lease_hash=NULL WHERE status IN ('queued','claimed')")
        # On restart, a process killed mid-execution must not silently re-run side effects.
        con.execute("UPDATE runs SET status='interrupted', finished_at=?, error='Service redémarré pendant l’exécution' WHERE status IN ('running','cancelling')", (now(),))


def audit(actor, action, target, detail=''):
    with session() as con:
        con.execute('INSERT INTO audit (actor,action,target,detail,created_at) VALUES (?,?,?,?,?)', (actor, action, str(target), detail[:1000], now()))
