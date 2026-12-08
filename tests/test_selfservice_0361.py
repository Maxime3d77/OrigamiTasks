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
