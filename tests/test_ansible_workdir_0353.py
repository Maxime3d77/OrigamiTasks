import shlex
import pytest
from app import integrations


def test_existing_repository_and_absolute_inventory():
    opts={'workdir':'/srv/automation/repository','playbook':'deploy.yml',
          'inventory':'/srv/inventory/hosts','ansible_binary':'/opt/venv/bin/ansible-playbook',
          'limit':'web,!maintenance','syntax_check':True}
    command=integrations.ansible_command(opts)
    assert shlex.split(command)==['cd','--','/srv/automation/repository','&&',
          '/opt/venv/bin/ansible-playbook','-i','/srv/inventory/hosts','./deploy.yml',
          '--limit','web,!maintenance','--syntax-check']


def test_profile_and_quoted_paths():
    opts={'workdir':"/srv/automation/space; echo BAD", 'playbook':'deploy.yml',
          'inventory':'inventory/hosts', 'load_profile':True,'list_hosts':True}
    argv=shlex.split(integrations.ansible_command(opts))
    assert argv[:2]==['bash','-c']
    assert '. "$HOME/.profile"' in argv[2]
    command=argv[2].split('fi; ',1)[1]
    assert shlex.split(command)[:4]==['cd','--',opts['workdir'],'&&']
    assert '--list-hosts' in command


@pytest.mark.parametrize('bad',[{'workdir':'relative'},
    {'playbook':'../outside.yml'},{'inventory':'-i'},
    {'ansible_binary':'/opt/venv/bin/sh'},{'limit':'-l host'},
    {'check':True,'syntax_check':True},{'inventory':'hosts\ninvalid'}])
def test_invalid_options(bad):
    opts={'workdir':'/srv/automation','playbook':'deploy.yml','inventory':'hosts'}
    opts.update(bad)
    with pytest.raises(integrations.IntegrationError):
        integrations.ansible_command(opts)
