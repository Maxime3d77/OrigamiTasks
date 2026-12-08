import httpx
import pytest
from app import integrations


def test_alias_resolution_and_safe_http_error(monkeypatch):
    calls=[]
    class Client:
        def __init__(self,**kwargs):
            assert not kwargs['follow_redirects']
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def get(self,url,headers):
            calls.append(url)
            return httpx.Response(200,json={'room_id':'!room:matrix.example.org'})
        def put(self,url,headers,json):
            calls.append(url)
            return httpx.Response(403,json={'errcode':'M_FORBIDDEN','error':'secret-remote-text'})
    monkeypatch.setattr(integrations.httpx,'Client',Client)
    with pytest.raises(integrations.IntegrationError,match='HTTP 403 M_FORBIDDEN') as ex:
        integrations.matrix_message({'room_id':'#room:matrix.example.org','message':'test'},
            {'homeserver':'https://matrix.example.org','token':'private-token'},1,'step',10)
    assert 'secret-remote-text' not in str(ex.value)
    assert '/directory/room/%23room' in calls[0]
    assert '/rooms/%21room' in calls[1]
