"""Persistent run queue + branchable graph interpreter."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from . import config, db, executor, notifications, dependencies, console_logs, live_logs

STOP = threading.Event()


def evaluate_condition(rule, ctx):
    if not rule or not rule.get('enabled', True):
        return True
    source = rule.get('source')
    if source == 'last_status':
        left = ctx['last'].get('status')
    elif source == 'last_exit_code':
        left = ctx['last'].get('exit_code')
    elif source == 'last_output':
        left = ctx['last'].get('output')
    elif source == 'variable':
        left = ctx['variables'].get(rule.get('key', ''), '')
    else:
        return False
    right = executor.interpolate(str(rule.get('value', '')), ctx)
    operator = rule.get('operator', 'equals')
    if operator == 'equals': return str(left) == right
    if operator == 'not_equals': return str(left) != right
    if operator == 'contains': return right in str(left)
    if operator == 'not_contains': return right not in str(left)
    if operator == 'exists': return left not in ('', None)
    return False


def run_graph(steps, run_id, step_exec=executor.execute, variables=None, job_id=None, cancel_check=None, job_name=None, resume=None):
    """Return terminal status. Loops cap at 200 transitions to prevent accidents."""
    cancelled=cancel_check or (lambda:False)
    if cancelled():
        return 'cancelled','Annulation demandée avant lancement'
    if not steps:
        return 'success', ''
    lookup = {s['id']: s for s in steps}
    order = [s['id'] for s in steps]
    failure_targets = {s.get('on_failure') for s in steps}
    ctx = {'run_id': run_id, 'job_id': job_id, 'job_name': job_name, 'work_status': 'running', 'started_monotonic': time.monotonic(), 'cancel_check': cancel_check, 'steps': {}, 'last': {}, 'variables': dict(variables or {})}
    current = order[0]
    completed=set()
    protected=set()
    if resume:
        current=resume['step']
        ctx.update({k:resume[k] for k in ('steps','last','variables','work_status')})
        protected=set(resume['completed'])
        completed=set(protected)
    for _ in range(200):
        if cancelled():
            return 'cancelled','Annulation demandée : aucune nouvelle étape lancée'
        if current in ('END', None):
            return 'success', ''
        if current == 'FAIL':
            return 'failed', 'Branche d’échec atteinte'
        if current not in lookup:
            return 'failed', f'Étape inconnue {current}'
        if current in protected:
            return 'failed','Reprise bloquée : le graphe revient vers une étape déjà réussie'
        step = lookup[current]
        index = order.index(current)
        # An implicit success edge must not enter an explicitly declared failure branch.
        default_next = next((target for target in order[index+1:] if target not in failure_targets), 'END')
        if not evaluate_condition(step.get('condition'), ctx):
            record_step(run_id, step, 'skipped', 0, 'Condition non remplie', 0)
            ctx['steps'][current] = {'status':'skipped','exit_code':0,'output':''}
            current = step.get('on_success') or default_next
            continue
        # Serialize before executing: no live callbacks, wall clock or decrypted
        # credentials are stored in the resumable context.
        checkpoint=json.dumps(dict(step=current,completed=sorted(completed),
                                   **{k:ctx[k] for k in ('steps','last','variables','work_status')}),
                              ensure_ascii=False)
        attempts = min(max(int(step.get('retries',0)), 0), 5) + 1
        result = None
        for attempt in range(1, attempts+1):
            if cancelled():
                return 'cancelled','Annulation demandée : aucune nouvelle tentative lancée'
            start = db.now()
            live_finish = None
            attempt_ctx = ctx
            if step.get('type') in ('ansible','ssh'):
                live_append,live_finish=live_logs.begin(run_id,step,attempt)
                attempt_ctx=dict(ctx,live_log=live_append)
            try:
                result = step_exec(step, attempt_ctx)
            except executor.StepError as exc:
                result = {'status':'failed', 'exit_code':exc.code, 'output':exc.output}
            except Exception as exc:
                # No tracebacks containing potential credential payloads in task output.
                result = {'status':'failed','exit_code':1,'output':f'{type(exc).__name__}: exécution impossible'}
            stopping=cancelled()
            if stopping and result.get('exit_code')==130:
                result=dict(result,status='cancelled')
            try:
                record_step(run_id, step, result['status'], result.get('exit_code'), result.get('output',''), attempt, start)
            finally:
                if live_finish:
                    live_finish()
            if stopping:
                return 'cancelled','Annulation demandée : vérifier le journal et les opérations distantes déjà déclenchées'
            if result['status'] == 'success':
                break
            if attempt < attempts:
                deadline=time.monotonic()+min(max(int(step.get('retry_delay',2)),0),60)
                while time.monotonic()<deadline:
                    if cancelled(): return 'cancelled','Annulation pendant le délai de nouvelle tentative'
                    time.sleep(min(.2,max(0,deadline-time.monotonic())))
        if result['status']=='success':
            completed.add(current)
        elif result['status']=='failed' and (step.get('on_failure') or 'FAIL')=='FAIL':
            # Only a terminal failure is resumable: do not reconstruct an
            # ambiguous failure branch or replay steps already completed.
            if current not in completed and len(checkpoint.encode('utf-8'))<=2*1024*1024:
                with db.session() as con:
                    con.execute('UPDATE runs SET failure_checkpoint=? WHERE id=?',(checkpoint,run_id))
        if result['status'] == 'success' and step.get('type') == 'set_variable':
            name = str(step.get('config',{}).get('name','')).strip()
            if name and len(name) <= 64:
                ctx['variables'][name] = executor.expand(step.get('config',{}).get('value',''),ctx)
        # Keep template substitutions small; full console output lives in step_runs.
        if step.get('type') in ('ansible','ssh'):
            result=dict(result,output=console_logs.limit_text(result.get('output',''),config.MAX_LOG_BYTES))
        ctx['steps'][current] = result
        ctx['last'] = result
        # A notification must not replace the status of the business operation.
        if step.get('type') != 'matrix':
            ctx['work_status'] = result['status']
        current = (step.get('on_success') or default_next) if result['status']=='success' else (step.get('on_failure') or 'FAIL')
    return 'failed', 'Nombre maximal de transitions (200) atteint'


def record_step(run_id, step, status, exit_code, output, attempt=1, started_at=None):
    with db.session() as con:
        con.execute('INSERT INTO step_runs (run_id,step_id,name,type,status,exit_code,output,attempt,started_at,finished_at) '
                    'VALUES (?,?,?,?,?,?,?,?,?,?)',
                    (run_id,step['id'],step['name'],step['type'],status,exit_code,(console_logs.limit_text(output,config.MAX_ANSIBLE_LOG_BYTES) if step['type'] in ('ansible','ssh') else str(output)[:config.MAX_LOG_BYTES]),attempt,started_at or db.now(),db.now()))


def enqueue(job, trigger, actor, variables=None):
    with db.session() as con:
        cur = con.execute('INSERT INTO runs (job_id,job_name,steps_snapshot,variables_json,notification_json,trigger,requested_by,queued_at,status) VALUES (?,?,?,?,?,?,?,?,?)',
                          (job['id'],job['name'],job['steps_json'] if isinstance(job['steps_json'],str) else json.dumps(job['steps_json']),
                           json.dumps(variables or {},ensure_ascii=False),
                           job.get('notification_json') if isinstance(job.get('notification_json'),str) else json.dumps(job.get('notification_json') or {}),
                           trigger,actor,db.now(),'queued'))
        return cur.lastrowid


from . import maintenance, execution_policy


def take():
    if maintenance.restoring(): return None
    with db.session() as con:
        con.execute('BEGIN IMMEDIATE')
        if maintenance.restoring(): return None
        row = execution_policy.candidate(con)
        if row:
            result = con.execute("UPDATE runs SET status='running',started_at=?,claimed_resource=? WHERE id=? AND status='queued'", (db.now(),row['admission_resource'],row['id']))
            if result.rowcount:
                return dict(row)
    return None


def process(run):
    stopped=False
    def cancel_check():
        nonlocal stopped
        if not stopped:
            with db.session() as con:
                row=con.execute('SELECT status FROM runs WHERE id=?',(run['id'],)).fetchone()
            stopped=not row or row['status'] in ('cancelling','cancelled')
        return stopped
    try:
        steps = json.loads(run['steps_snapshot'])
        status, error = run_graph(steps, run['id'],variables=json.loads(run.get('variables_json') or '{}'),job_id=run.get('job_id'),cancel_check=cancel_check,job_name=run.get('job_name'),resume=json.loads(run.get('resume_context') or 'null'))
    except Exception as exc:
        status,error = 'failed',f'Erreur moteur: {type(exc).__name__}'
    with db.session() as con:
        # Atomic finalisation + dependent enqueue: never lose or double
        # schedule a child after restart or repeated completion callbacks.
        con.execute("BEGIN IMMEDIATE")
        row=con.execute('SELECT status FROM runs WHERE id=?',(run['id'],)).fetchone()
        if row and row['status']=='cancelling':
            status='cancelled'
            error=error or 'Annulation demandée en fin d’étape'
        changed=con.execute(
            "UPDATE runs SET status=?,error=?,finished_at=? "
            "WHERE id=? AND status IN ('running','cancelling')",
            (status,error,db.now(),run['id'])
        )
        if changed.rowcount and status!='cancelled' and run.get('trigger') not in ('portal','resume'):
            dependencies.enqueue_followups(
                con,source_run_id=run['id'],source_job_id=run['job_id'],
                status=status)
    if not changed.rowcount:
        return
    db.audit('engine', 'run.finished', run['id'], status)
    # Notification delivery never changes execution status; surface SMTP errors
    # separately in the run detail and audit trail, without exposing secrets.
    try:
        notice_status,notice_error=notifications.send(run['id'],run,status,error)
    except Exception as exc:
        notice_status="failed"
        notice_error="Envoi du rapport : échec SMTP ("+type(exc).__name__+")"
    with db.session() as con:
        con.execute('UPDATE runs SET notification_status=?,notification_error=? WHERE id=?',
                    (notice_status,notice_error,run['id']))
    if notice_status=="failed":
        db.audit('engine','run.notification.failed',run['id'],notice_error)
    elif notice_status=="sent":
        db.audit('engine','run.notification.sent',run['id'],"rapport de fin d'exécution")


def loop():
    # The database controls admission; futures also bound the local pool.
    with ThreadPoolExecutor(max_workers=8,thread_name_prefix='origami-step') as pool:
        pending=set()
        while not STOP.is_set():
            pending={f for f in pending if not f.done()}
            next_run = take() if len(pending)<8 else None
            if next_run:
                pending.add(pool.submit(process,next_run))
            else:
                STOP.wait(0.7)


def start():
    STOP.clear()
    threading.Thread(target=loop, name='origami-engine', daemon=True).start()
