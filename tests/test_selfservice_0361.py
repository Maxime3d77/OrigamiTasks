import pytest
from app import selfservice

def job():
    return {'steps_json':[{'id':'deploy','type':'ansible','config':{'limit':'','check':False}},
                          {'id':'notice','type':'matrix','config':{'message':'Target {{ var.target }}'}}],
            'notification_json':{}}

def payload():
    return {'job_id':1,'name':'Deploy','enabled':True,'users':['Operator'],'groups':['Team'],
            'fields':[{'key':'target','label':'Target','step_id':'deploy','binding':'ansible_limit','choices':['server-01','server-02'],'default':''},
                      {'key':'mode','label':'Mode','step_id':'deploy','binding':'ansible_mode','choices':['check','execute'],'default':'check'}]}

def test_allowlisted_snapshot_and_acl():
    j=job()
    form=selfservice.normalize(payload(),j)
    assert selfservice.allowed(form,{'role':'viewer','username':'operator'})
    assert selfservice.allowed(form,{'role':'viewer','username':'other','groups_json':['TEAM']})
    assert not selfservice.allowed(form,{'role':'viewer','username':'other'})
    steps,inputs,reason=selfservice.snapshot(form,j,{'inputs':{'target':'server-01','mode':'check'},'reason':'test'})
    assert steps[0]['config']['limit']=='server-01'
    assert steps[0]['config']['check'] is True
    assert steps[1]['config']['message']=='Target server-01'
    assert j['steps_json'][0]['config']['limit']==''
    assert 'step_id' not in selfservice.public(form)['fields'][0]

@pytest.mark.parametrize('bad',['all','*','server-01,server-02','server-01;echo bad','server-01\n'])
def test_bad_host_rejected(bad):
    p=payload();p['fields'][0]['choices']=[bad]
    with pytest.raises(selfservice.FormError): selfservice.normalize(p,job())

def test_undeclared_and_missing_inputs_rejected():
    form=selfservice.normalize(payload(),job())
    for inputs in ({'target':'all','mode':'execute'},{'target':'server-01'},{'target':'server-01','mode':'check','extra':'x'}):
        with pytest.raises(selfservice.FormError): selfservice.snapshot(form,job(),{'inputs':inputs})

def test_workflow_revision_changes():
    j=job();before=selfservice.revision(j);j['steps_json'][0]['config']['limit']='other'
    assert selfservice.revision(j)!=before

def test_service_binding_only_fixed_command():
    j={'steps_json':[{'id':'restart','type':'ssh','config':{'connection_mode':'manual','script':'sudo -n systemctl restart {{ var.service }}'}}]}
    p={'job_id':1,'name':'Restart','fields':[{'key':'service','label':'Service','step_id':'restart','binding':'ssh_service','choices':['nginx.service']}]}
    form=selfservice.normalize(p,j)
    steps,_,_=selfservice.snapshot(form,j,{'inputs':{'service':'nginx.service'}})
    assert steps[0]['config']['script']=='sudo -n systemctl restart nginx.service'
    j['steps_json'][0]['config']['script']+='; echo bad'
    with pytest.raises(selfservice.FormError): selfservice.normalize(p,j)


def test_portal_api_separate_permissions_and_immutable_execution(monkeypatch):
    import json
    from app import db,security,engine
    from app.main import app
    from fastapi.testclient import TestClient
    db.initialize()
    current={'id':910001,'role':'admin','username':'portal-admin','groups_json':[]}
    monkeypatch.setattr(security,'get_user',lambda *a,**kw:current)
    j=job()
    with db.session() as con:
        job_id=con.execute("INSERT INTO jobs(name,steps_json,created_by,created_at,updated_at) VALUES (?,?,?,?,?)",
                           ('Portal example',json.dumps(j['steps_json']),'test',db.now(),db.now())).lastrowid
    form_id=None
    run_id=None
    try:
        client=TestClient(app)
        definition=dict(payload(),job_id=job_id,show_logs=True,require_reason=True)
        response=client.post('/api/admin/portal/forms',json=definition)
        assert response.status_code==200,response.text
        form_id=response.json()['id']
        url=f'/api/portal/forms/{form_id}/run'
        request={'inputs':{'target':'server-01','mode':'check'},'reason':'Certificate test'}
        current.update(id=910002,role='viewer',username='operator')
        assert form_id in [x['id'] for x in client.get('/api/portal/forms').json()['items']]
        assert client.get(f'/api/jobs/{job_id}').status_code==403
        assert client.post(f'/api/jobs/{job_id}/run').status_code==403
        assert client.get('/api/admin/portal/forms').status_code==403
        assert client.post(url,json={'inputs':{'target':'all','mode':'check'},'reason':'test'}).status_code==422
        assert client.post(url,json=dict(request,reason='')).status_code==422
        response=client.post(url,json=request)
        assert response.status_code==200,response.text
        run_id=response.json()['run_id']
        with db.session() as con:
            row=con.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone()
            assert row['trigger']=='portal'
            assert json.loads(row['steps_snapshot'])[0]['config']['limit']=='server-01'
            assert json.loads(con.execute('SELECT steps_json FROM jobs WHERE id=?',(job_id,)).fetchone()[0])[0]['config']['limit']==''
        engine.record_step(run_id,{'id':'deploy','name':'Deploy','type':'ansible'},'success',0,'Test log')
        with db.session() as con:
            step_id=con.execute('SELECT id FROM step_runs WHERE run_id=?',(run_id,)).fetchone()[0]
        log=f'/api/runs/{run_id}/steps/{step_id}/log'
        assert client.get(log).text=='Test log'
        assert client.get(f'/api/runs/{run_id}').json()['portal_owned']
        assert client.get(f'/api/runs/{run_id}/live').status_code==200
        assert run_id in [x['run_id'] for x in client.get('/api/portal/requests').json()['items']]
        current.update(id=910003,username='other',groups_json=['Team'])
        assert client.get(log).status_code==403
        assert client.post(f'/api/runs/{run_id}/cancel').status_code==403
        assert run_id not in [x['run_id'] for x in client.get('/api/portal/requests').json()['items']]
        current.update(id=910002,username='different')
        assert client.get(log).status_code==403
        current.update(id=910002,username='operator',groups_json=[])
        assert client.post(f'/api/runs/{run_id}/cancel').json()['status']=='cancelled'
        with db.session() as con:
            changed=job()['steps_json']
            changed[0]['config']['limit']='server-02'
            con.execute('UPDATE jobs SET steps_json=? WHERE id=?',(json.dumps(changed),job_id))
        assert client.post(url,json=request).status_code==409
        assert form_id not in [x['id'] for x in client.get('/api/portal/forms').json()['items']]
        current.update(id=910001,role='admin',username='portal-admin')
        assert client.delete(f'/api/admin/portal/forms/{form_id}').status_code==200
        current.update(id=910002,role='viewer',username='operator')
        assert client.get(log).status_code==403
        assert run_id in [x['run_id'] for x in client.get('/api/portal/requests').json()['items']]
    finally:
        with db.session() as con:
            if run_id: con.execute('DELETE FROM runs WHERE id=?',(run_id,))
            if form_id: con.execute('DELETE FROM portal_forms WHERE id=?',(form_id,))
            con.execute('DELETE FROM jobs WHERE id=?',(job_id,))
