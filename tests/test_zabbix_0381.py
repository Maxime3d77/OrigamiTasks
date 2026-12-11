import pytest
from app import db, config, zabbix_hooks

def test_zabbix_rule_and_dedup(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    db.initialize()
    with db.session() as con:
        jid=con.execute("INSERT INTO jobs(name,created_by,created_at,updated_at) VALUES (?,?,?,?)",('Test','admin',db.now(),db.now())).lastrowid
    rule=zabbix_hooks.save(dict(trigger_id='42',job_id=jid,enabled=True,cooldown=900))
    def event(n,value='1'):
        return dict(trigger_id='42',event_id=str(n),event_value=value)
    with pytest.raises(zabbix_hooks.HookError):
        zabbix_hooks.receive(rule['id'],'bad',event(1))
    assert zabbix_hooks.receive(rule['id'],rule['token'],event(1,'0'))['status']=='ignored_recovery'
    result=zabbix_hooks.receive(rule['id'],rule['token'],event(1))
    assert result['status']=='queued'
    assert zabbix_hooks.receive(rule['id'],rule['token'],event(1))['status']=='duplicate'
    assert zabbix_hooks.receive(rule['id'],rule['token'],event(2))['status']=='suppressed'
    assert 'token_hash' not in zabbix_hooks.list_rules()[0]
