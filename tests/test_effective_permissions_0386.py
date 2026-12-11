from app import security

def test_explain_permissions():
    job={'name':'Test','folder':'Production/Linux','acl_json':{'user_logs':['42']}}
    user={'id':42,'role':'operator','groups_json':['ops'],'enabled':1}
    folders={'Production':{'run':['ops'],'logs':[],'cancel':[]}}
    r=security.explain_permissions(user,job,folders)
    assert r['run']['allowed'] and r['run']['sources'][0]['name']=='Production'
    assert r['logs']['allowed'] and r['logs']['sources'][0]['type']=='workflow'
    assert not r['cancel']['allowed']
    assert not security.explain_permissions(dict(user,enabled=0),job,folders)['view']['allowed']
    assert not security.explain_permissions(dict(user,role='viewer'),job,folders)['run']['allowed']
