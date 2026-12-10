import pytest
from app import config, console_logs, executor, engine, live_logs, cancellation


@pytest.mark.parametrize('platform', ['linux', 'windows'])
def test_ssh_step_enables_live_output(monkeypatch, platform):
    calls=[]
    def ssh(command, opts, cred, timeout):
        calls.append((command,opts))
        opts['_live_log'](b'ready')
        return 0,'x'*100000
    monkeypatch.setattr(executor,'_ssh',ssh)
    output=[]
    result=executor.execute({'type':'ssh','config':{'platform':platform,'script':'echo ready'}},
                            {'live_log':output.append,'cancel_check':lambda:False})
    assert calls[0][1]['_ssh_console'] is True
    assert calls[0][1]['_ansible_console'] is False
    assert output==[b'ready']
    assert len(result['output'])==100000
    assert console_logs.budget_for('ssh')==config.MAX_ANSIBLE_LOG_BYTES


def test_graph_ssh_live_and_bounded_template(monkeypatch):
    recorded=[]
    monkeypatch.setattr(engine,'record_step',lambda *a,**kw:recorded.append(a))
    def execute(step,ctx):
        if step['type']=='ssh':
            ctx['live_log'](b'hello')
            assert live_logs.snapshot(42)['output']=='hello'
            return {'status':'success','exit_code':0,'output':'x'*100000}
        assert len(ctx['steps']['one']['output'].encode())<=config.MAX_LOG_BYTES
        return {'status':'success','exit_code':0,'output':''}
    status,_=engine.run_graph([{'id':'one','name':'SSH','type':'ssh'},
                              {'id':'two','name':'Next','type':'shell'}],42,execute)
    assert status=='success'
    assert len(recorded[0][4])==100000
    assert live_logs.snapshot(42) is None


def test_ssh_wrapper_keeps_legacy_linux_fallback():
    command=cancellation.ssh_remote_command("bash -lc 'echo ready'")
    assert 'command -v python3' in command
    assert "else bash -lc 'echo ready'; fi" in command
