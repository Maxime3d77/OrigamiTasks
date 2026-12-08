import pytest
from app import selfservice, integrations, executor

def job():
    return {'steps_json':[{'id':'deploy','type':'ansible','config':{'playbook':'deploy.yml','inventory':'hosts','limit':'','check':True}}]}

def definition():
    return {'job_id':1,'name':'Deploy','fields':[{'key':'target','label':'Target','step_id':'deploy','binding':'ansible_limit','source':'manual','choices':[]}]}

def test_manual_target_without_import():
    j=job()
    form=selfservice.normalize(definition(),j)
    assert selfservice.public(form)['fields'][0]['source']=='manual'
    steps,_,_=selfservice.snapshot(form,j,{'inputs':{'target':'server-01'}})
    assert steps[0]['config']['limit']=='server-01'
    assert steps[0]['portal_manual_host']=='server-01'
    assert steps[0]['config']['check'] is True
    assert j['steps_json'][0]['config']['limit']==''
    for value in ('','all','*','server-01,server-02','-l','server-01;echo bad','server-01\n'):
        with pytest.raises(selfservice.FormError):
            selfservice.snapshot(form,j,{'inputs':{'target':value}})

def preview(*hosts):
    return 'playbook: deploy.yml\n  play #1 (web): web TAGS: []\n    pattern: [web]\n    hosts (%d):\n'%len(hosts)+''.join('      '+h+'\n' for h in hosts)

def test_preview_only_allows_exact_single_alias():
    integrations.validate_single_playbook_host(preview('server-01'),'server-01')
    for output in (preview(),preview('server-02'),preview('server-01','server-02'),'unexpected'):
        with pytest.raises(integrations.IntegrationError):
            integrations.validate_single_playbook_host(output,'server-01')

def test_preflight_before_actual_execution(monkeypatch):
    j=job()
    form=selfservice.normalize(definition(),j)
    steps,_,_=selfservice.snapshot(form,j,{'inputs':{'target':'server-01'}})
    calls=[]
    def ssh(command,*args):
        calls.append(command)
        return (0,preview('server-01')) if '--list-hosts' in command else (0,'done')
    monkeypatch.setattr(executor,'_ssh',ssh)
    result=executor.execute(steps[0],{})
    assert result['status']=='success'
    assert len(calls)==2 and '--list-hosts' in calls[0] and '--check' in calls[1]
    calls.clear()
    def bad(command,*args):
        calls.append(command)
        return 0,preview('server-01','server-02')
    monkeypatch.setattr(executor,'_ssh',bad)
    with pytest.raises(executor.StepError): executor.execute(steps[0],{})
    assert len(calls)==1


def test_failed_preflight_preserves_diagnostics(monkeypatch):
    j=job()
    form=selfservice.normalize(definition(),j)
    steps,_,_=selfservice.snapshot(form,j,{'inputs':{'target':'server-01'}})
    monkeypatch.setattr(executor,'_ssh',lambda *a:(4,'WARNING: Could not match supplied host pattern'))
    with pytest.raises(executor.StepError) as err:
        executor.execute(steps[0],{})
    assert err.value.code==4
    assert 'Could not match supplied host pattern' in err.value.output
    assert '--list-hosts' in err.value.output
    monkeypatch.setattr(executor,'_ssh',lambda *a:(0,preview('server-02')))
    with pytest.raises(executor.StepError) as err:
        executor.execute(steps[0],{})
    assert 'server-02' in err.value.output
