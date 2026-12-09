import pytest
from app import sso, config


def test_multiple_roles_and_legacy(monkeypatch):
    monkeypatch.setattr(config, 'COOKIE_SECURE', True)
    cfg = dict(sso.DEFAULTS, admin_group=['/Admins', '/Team A', '/admins'],
               operator_group=['/Ops', '/Team A'], viewer_group='/Readers')
    cfg = sso.validate(cfg)
    assert cfg['admin_group'] == ['/admins', '/team a']
    assert cfg['viewer_group'] == ['/readers']
    assert sso.group_role(cfg, ['/team a', '/ops', '/readers']) == 'admin'
    assert sso.group_role(cfg, ['/ops', '/readers']) == 'operator'
    assert sso.group_role(cfg, ['/readers']) == 'viewer'
    assert sso.group_role(cfg, ['admins']) is None
    assert sso.group_role(cfg, ['/unrelated']) is None
    assert sso.group_role(dict(sso.DEFAULTS, admin_group='/admins'), ['/admins']) == 'admin'


@pytest.mark.parametrize('bad', [None, 42, {}, [42], ['local:admins'], ['a'*121], ['a\x00b'], ['a']*1001])
def test_invalid_group_lists(bad):
    with pytest.raises(sso.SSOError):
        sso.validate(dict(sso.DEFAULTS, admin_group=bad))


def test_empty_enabled_groups(monkeypatch):
    monkeypatch.setattr(config, 'COOKIE_SECURE', True)
    with pytest.raises(sso.SSOError, match='Au moins un groupe'):
        sso.validate(dict(sso.DEFAULTS, enabled=True, issuer='https://identity.example.org',
                          base_url='https://tasks.example.org', client_id='test', client_secret='test',
                          admin_group=[' ', ''], operator_group=[], viewer_group=[]))
