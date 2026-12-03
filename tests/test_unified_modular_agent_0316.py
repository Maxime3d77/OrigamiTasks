"""Regressions for Standard and Proxmox task agents after PRA removal."""
import importlib.util
import json
from pathlib import Path
import stat

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import agents, db, agent_modules
from app.main import app

ROOT=Path(__file__).resolve().parents[1]


def create_agent(platform='linux'):
    result=agents.register('ci-orchestrator-'+platform,platform,'modules')
    creds=agents.enroll({
        'agent_id':result['id'],'enrollment_token':result['enrollment_token'],
        'platform':platform,'hostname':'ci-orchestrator-'+platform
    })
    return result['id'],creds['token']


def cleanup(agent_id):
    with db.session() as con:
        con.execute('DELETE FROM agent_tasks WHERE agent_id=?',(agent_id,))
        con.execute('DELETE FROM agents WHERE id=?',(agent_id,))


def test_standard_proxmox_roles_and_legacy_pra_rejected():
    ident,_=create_agent()
    win,_=create_agent('windows')
    try:
        for bad in ({'standard':False,'proxmox':False},
                    {'standard':True,'proxmox':True,'pra':True},
                    {'standard':True,'proxmox':False,'pra':False}):
            with pytest.raises(HTTPException):
                agent_modules.set_modules(ident,bad)
        result=agent_modules.set_modules(ident,{'standard':True,'proxmox':True})
        assert result['revision']==2
        assert agent_modules.bundle(ident)['modules']=={'standard':True,'proxmox':True}
        assert 'pra_policy' not in agent_modules.bundle(ident)
        assert agent_modules.set_modules(ident,{'standard':True,'proxmox':True})['revision']==2
        with pytest.raises(HTTPException,match='Linux'):
            agent_modules.set_modules(win,{'standard':True,'proxmox':True})
        assert agent_modules.set_modules(win,{'standard':True,'proxmox':False})['revision']==1
    finally:
        cleanup(ident)
        cleanup(win)


def test_poll_delivers_standard_proxmox_policy_and_ack():
    ident,_=create_agent()
    try:
        agent_modules.set_modules(ident,{'standard':True,'proxmox':True})
        with db.session() as con:
            agent=dict(con.execute('SELECT * FROM agents WHERE id=?',(ident,)).fetchone())
        response=agents.poll(agent,{'hostname':'ci-orchestrator-linux','version':'0.3.45',
                                   'modules_applied_revision':0,
                                   'modules_status':{'standard':'ready','pra':'passive'}})
        assert response['task'] is None
        assert response['modules_revision']==2
        assert response['modules']=={'standard':True,'proxmox':True}
        assert 'site' not in response
        assert 'pra_policy' not in response
        agents.poll(agent,{'hostname':'ci-orchestrator-linux','version':'0.3.45',
                           'modules_applied_revision':2,
                           'modules_status':{'standard':'ready','proxmox':'configured',
                                             'pra':'passive'}})
        with db.session() as con:
            recorded=dict(con.execute('SELECT * FROM agents WHERE id=?',(ident,)).fetchone())
        assert agent_modules.describe(recorded)['modules_status']=={
            'standard':'ready','proxmox':'configured'}
        with pytest.raises(HTTPException):
            agents.poll(agent,{'modules_applied_revision':500,
                               'modules_status':{'standard':'ready'}})
    finally:
        cleanup(ident)


def test_linux_policy_atomic_and_no_pra_worker(tmp_path,monkeypatch):
    spec=importlib.util.spec_from_file_location('ci_task_agent',ROOT/'agents/linux/agent.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module,'MODULES_FILE',tmp_path/'modules.json')
    module.apply_modules({'modules':{'standard':True,'proxmox':True},
                          'modules_revision':3},12)
    assert stat.S_IMODE(module.MODULES_FILE.stat().st_mode)==0o600
    payload=json.loads(module.MODULES_FILE.read_text())
    assert payload['modules']=={'standard':True,'proxmox':True}
    assert module.module_report(12)['modules_status']['proxmox']=='configured'
    module.apply_modules({'modules':{'standard':True,'proxmox':True,'pra':True},
                          'modules_revision':4},12)
    assert json.loads(module.MODULES_FILE.read_text())==payload
    assert not (ROOT/'agents/linux/pra_worker.py').exists()


def test_installer_only_installs_task_agent():
    linux=(ROOT/'app/agents.py').read_text()
    updater=(ROOT/'app/agent_updates.py').read_text()
    js=(ROOT/'static/app.js').read_text()
    assert 'origamitasks-agent.service' in linux
    assert 'origamitasks-agent-pra.service' not in linux
    assert 'MemoryMax=192M' in linux
    assert 'origamitasks-agent-pra.service' in updater  # legacy cleanup on upgrade
    assert 'function openAgentModulesForm(' in js
    assert "f.has('pra')" not in js


def test_module_endpoint_admin_only_and_safe_default():
    with TestClient(app) as client:
        assert client.put('/api/agents/1/modules',json={
            'standard':True,'proxmox':True}).status_code in (401,403)
    ident,_=create_agent()
    try:
        with db.session() as con:
            row=dict(con.execute('SELECT * FROM agents WHERE id=?',(ident,)).fetchone())
        desc=agent_modules.describe(row)
        assert desc['modules']=={'standard':True,'proxmox':False}
        assert desc['modules_in_sync'] is False
    finally:
        cleanup(ident)
