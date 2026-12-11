from app import engine

def test_resume_preserves_context_and_does_not_repeat_success(monkeypatch):
    monkeypatch.setattr(engine,'record_step',lambda *a,**kw:None)
    called=[]
    steps=[{'id':'one','name':'One','type':'set_variable','config':{'name':'value','value':'hello'}},
           {'id':'two','name':'Two','type':'shell','on_success':'one'}]
    resume={'step':'two','completed':['one'],'steps':{'one':{'status':'success','exit_code':0,'output':'hello'}},
            'last':{'status':'success','exit_code':0,'output':'hello'},'variables':{'value':'hello'},'work_status':'success'}
    def execute(step,ctx):
        called.append(step['id'])
        assert ctx['variables']['value']=='hello'
        assert ctx['steps']['one']['output']=='hello'
        return {'status':'success','exit_code':0,'output':'done'}
    status,error=engine.run_graph(steps,123,execute,resume=resume)
    assert status=='failed' and 'déjà réussie' in error
    assert called==['two']
