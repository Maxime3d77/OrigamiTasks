import subprocess
import sys
import time
from app import cancellation, executor, engine


def test_duration(monkeypatch):
    monkeypatch.setattr(cancellation.time,'monotonic',lambda: 3800.9)
    ctx={'started_monotonic':100.0}
    assert executor.interpolate('{{ run.duration }} / {{ run.duration_seconds }}',ctx)=='1 h 01 min 40 s / 3700'


def test_remote_wrapper_normal_exit():
    p=subprocess.Popen([sys.executable,'-u','-c',cancellation.REMOTE_WRAPPER,'printf ready'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    assert p.stdout.read(5)==b'ready'
    assert p.wait(timeout=5)==0
    p.stdin.close()


def test_remote_wrapper_cancels_only_its_command():
    p=subprocess.Popen([sys.executable,'-u','-c',cancellation.REMOTE_WRAPPER,'echo ready; sleep 60'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        assert p.stdout.readline()==b'ready\n'
        p.stdin.write(b'cancel\n');p.stdin.flush()
        assert p.wait(timeout=8)==130
    finally:
        if p.poll() is None: p.kill()
        p.stdin.close()


def test_cancel_graph_no_failure_branch_or_retry(monkeypatch):
    calls=[]
    recorded=[]
    stop=False
    monkeypatch.setattr(engine,'record_step',lambda *a,**kw:recorded.append(a))
    def execute(step,ctx):
        nonlocal stop
        calls.append(step['id'])
        stop=True
        return {'status':'failed','exit_code':130,'output':'partial output'}
    steps=[{'id':'one','name':'Deploy','type':'ansible','retries':3,'on_failure':'notify'},
           {'id':'notify','name':'Notify','type':'matrix'}]
    status,_=engine.run_graph(steps,42,execute,cancel_check=lambda:stop)
    assert status=='cancelled'
    assert calls==['one']
    assert recorded[0][2]=='cancelled'
    assert recorded[0][4]=='partial output'
