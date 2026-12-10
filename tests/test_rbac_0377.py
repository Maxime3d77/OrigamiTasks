from app import security

def test_individual_and_group_permissions():
    user={'id':42,'role':'operator','groups_json':['team']}
    job={'acl_json':{'user_run':['42'],'logs':['team'],'cancel':[]}}
    assert security.can_job(user,job,'view')
    assert security.can_job(user,job,'run')
    assert security.can_job(user,job,'logs')
    assert not security.can_job(user,job,'cancel')
    assert not security.can_job(user,job,'edit')
    assert not security.can_job(dict(user,id=43),job,'run')
    assert not security.can_job(dict(user,role='viewer'),job,'run')
    assert security.can_job(dict(user,role='admin'),{},'cancel')

def test_legacy_and_explicit_empty_acl():
    user={'id':42,'role':'operator','groups_json':['team']}
    legacy={'acl_json':{'edit':['team']}}
    assert all(security.can_job(user,legacy,p) for p in security.JOB_PERMISSIONS)
    explicit={'acl_json':{'edit':['team'],'logs':[],'cancel':[]}}
    assert not security.can_job(user,explicit,'logs')
    assert not security.can_job(user,explicit,'cancel')
    assert not security.can_job(user,{},'view')
