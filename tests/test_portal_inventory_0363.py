import json
import subprocess
import sys
import pytest
from app import integrations, executor


def test_inventory_parser_only_returns_individual_hosts():
    data={'_meta':{'hostvars':{'server-01':{'secret':'never-return'},'shared':{},'server-02':{}}},
          'all':{'children':['shared']},'shared':{'hosts':['server-01','shared','server-02','bad,host']}}
    result=subprocess.run([sys.executable,'-c',integrations.INVENTORY_HOSTS_SCRIPT],input=json.dumps(data),text=True,capture_output=True,check=True)
    assert result.stdout.strip()=='ORIGAMI_INVENTORY_HOSTS=["server-01", "server-02"]'
    assert 'never-return' not in result.stdout


def test_inventory_command_uses_existing_environment():
    command=integrations.ansible_inventory_command({'workdir':'/srv/repository','inventory':'/srv/hosts','playbook':'deploy.yml','ansible_binary':'/opt/venv/bin/ansible-playbook','load_profile':True})
    assert '/opt/venv/bin/ansible-inventory' in command
    assert '/srv/hosts' in command and '/srv/repository' in command
    assert '--list' in command and 'pipefail' in command


def test_discovery_uses_saved_connection(monkeypatch):
    monkeypatch.setattr(executor,'credential',lambda i:{'username':'operator'})
    def ssh(command,opts,cred,timeout):
        assert opts['host']=='runner.example.org' and 'ssh_server_id' not in opts
        return 0,'ORIGAMI_INVENTORY_HOSTS=["server-01"]\n[STDERR]\nwarning'
    monkeypatch.setattr(executor,'_ssh',ssh)
    step={'config':{'connection_mode':'manual','host':'runner.example.org','credential_id':1,'ssh_server_id':12,'workdir':'/srv/repo','inventory':'hosts','playbook':'deploy.yml'}}
    assert executor.discover_ansible_hosts(step)==['server-01']
    monkeypatch.setattr(executor,'_ssh',lambda *a:(1,'private inventory data'))
    with pytest.raises(executor.StepError): executor.discover_ansible_hosts(step)
