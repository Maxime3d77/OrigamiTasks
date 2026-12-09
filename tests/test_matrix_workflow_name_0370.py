from app import engine,executor,deep_links,matrix_format


def test_graph_passes_snapshotted_workflow_name(monkeypatch):
    monkeypatch.setattr(engine,'record_step',lambda *a,**kw:None)
    seen=[]
    def execute(step,ctx):
        seen.append(executor.interpolate('{{ job.name }} / {{ workflow.name }}',ctx))
        return {'status':'success','exit_code':0,'output':''}
    status,_=engine.run_graph([{'id':'one','name':'Notice','type':'matrix'}],42,execute,job_name='Certificate deployment')
    assert status=='success'
    assert seen==['Certificate deployment / Certificate deployment']


def test_workflow_name_literal_in_markdown():
    name='Deploy [test](https://example.org) *prod*'
    ctx={'job_name':name}
    assert executor.interpolate('{{ job.name }}',ctx)==name
    rendered=matrix_format.message_content(executor.interpolate('**{{ job.name }}**',dict(ctx,matrix_name_markdown=True)),'markdown')
    assert rendered['body']==name
    assert '<strong>' in rendered['formatted_body']
    assert '<a ' not in rendered['formatted_body']
    assert '<em>' not in rendered['formatted_body']
    assert executor.interpolate('{{ job.name }}',{})==''


def test_preview_name():
    assert deep_links.preview_message('**{{ job.name }}**')=='**Déploiement de certificats**'
    assert deep_links.preview_message('{{ workflow.name }}')=='Déploiement de certificats'
