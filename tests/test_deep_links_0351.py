import pytest
from app import deep_links, executor, engine, matrix_format


def test_runtime_links_and_preview(monkeypatch):
    monkeypatch.setattr(deep_links.agent_settings, 'current',
                        lambda: {'controller_url':'https://tasks.example.org'})
    ctx = {'run_id':123,'job_id':42,'variables':{},'steps':{}}
    text = '[#{{ run.id }}]({{ run.url }})\n[Workflow]({{ job.url }})'
    content = matrix_format.message_content(executor.interpolate(text,ctx),'markdown')
    assert 'href="https://tasks.example.org/#/runs/123"' in content['formatted_body']
    assert 'href="https://tasks.example.org/#/jobs/42"' in content['formatted_body']
    assert executor.interpolate('{{ workflow.id }}',ctx)=='42'
    assert executor.interpolate('{{ workflow.url }}',ctx).endswith('/#/jobs/42')
    assert 'https://tasks.example.org/#/runs/123' in deep_links.preview_message(text)


def test_origin_override_and_invalid_values(monkeypatch):
    monkeypatch.setattr(deep_links.agent_settings,'current',lambda:{'controller_url':''})
    assert deep_links.resource_url('jobs',42,'https://console.example.net/')=='https://console.example.net/#/jobs/42'
    for value in ('javascript:alert(1)','https://example.org/path','https://example.org#fragment','https://user@example.org','https://example.org)'):
        with pytest.raises(ValueError):
            deep_links.resource_url('runs',1,value)
    with pytest.raises(executor.StepError,match='URL HTTPS'):
        executor.interpolate('{{ run.url }}',{'run_id':1})
    with pytest.raises(ValueError):
        deep_links.resource_url('jobs',None,'https://tasks.example.org')


def test_engine_propagates_workflow_id(monkeypatch):
    monkeypatch.setattr(engine,'record_step',lambda *args,**kwargs:None)
    def runner(step,ctx):
        assert ctx['job_id']==42
        assert ctx['run_id']==123
        return {'status':'success','exit_code':0,'output':''}
    assert engine.run_graph([{'id':'one'}],123,runner,job_id=42)[0]=='success'
