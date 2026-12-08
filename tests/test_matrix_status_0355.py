import pytest
from app import engine, executor

@pytest.mark.parametrize('status,terminal', [('success','success'),('failed','failed')])
def test_notification_status_tracks_business_step(monkeypatch,status,terminal):
    monkeypatch.setattr(engine,'record_step',lambda *a,**kw:None)
    observed=[]
    steps=[
        {'id':'operation','type':'ssh','on_success':'ok','on_failure':'ko'},
        {'id':'ok','type':'matrix','on_success':'notice','on_failure':'FAIL'},
        {'id':'ko','type':'matrix','on_success':'notice','on_failure':'FAIL'},
        {'id':'notice','type':'matrix','on_success':'END' if status=='success' else 'FAIL','on_failure':'FAIL'},
    ]
    def run(step,ctx):
        if step['id']=='operation':
            assert executor.interpolate('{{ run.status }}',ctx)=='RUNNING'
            return {'status':status,'exit_code':0 if status=='success' else 1,'output':''}
        observed.append(executor.interpolate('{{ run.status }}/{{ last.status }}',ctx))
        return {'status':'success','exit_code':0,'output':''}
    assert engine.run_graph(steps,123,run)[0]==terminal
    assert observed==[status.upper()+'/'+status.upper(),status.upper()+'/SUCCESS']
