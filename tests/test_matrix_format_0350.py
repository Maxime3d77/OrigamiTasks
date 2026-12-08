import httpx
import pytest
from app import integrations, matrix_format
from fastapi.testclient import TestClient
from app.main import app


def test_plain_compatibility_and_rich_format():
    source = '**Success**\n_Completed_ ✅\n[Console](https://tasks.example.org)'
    assert matrix_format.message_content(source) == {'msgtype':'m.text','body':source}
    result = matrix_format.message_content(source,'markdown')
    assert result['format'] == 'org.matrix.custom.html'
    assert '<strong>Success</strong>' in result['formatted_body']
    assert '<em>Completed</em>' in result['formatted_body']
    assert '<br' in result['formatted_body']
    assert '<a href="https://tasks.example.org">' in result['formatted_body']
    assert '✅' in result['body']
    assert '**' not in result['body']


def test_unsafe_html_and_links_are_not_rendered():
    result = matrix_format.message_content(
        '<script>alert(1)</script>\n[bad](javascript:alert%281%29)\n![image](https://example.org/image.png)',
        'markdown')
    assert '<script>' not in result['formatted_body']
    assert 'href="javascript:' not in result['formatted_body']
    assert '<img' not in result['formatted_body']
    with pytest.raises(matrix_format.MessageFormatError):
        matrix_format.message_content('test','html')


def test_delivery_sends_rich_matrix_payload(monkeypatch):
    payloads=[]
    class Client:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def put(self,url,headers,json):
            payloads.append(json)
            return httpx.Response(200,json={'event_id':'$event'})
    monkeypatch.setattr(integrations.httpx,'Client',Client)
    opts={'room_id':'!room:matrix.example.org','message':'**OK** ✅','message_format':'markdown'}
    integrations.matrix_message(opts,{'homeserver':'https://matrix.example.org','token':'test-token'},1,'step',10)
    assert payloads[0]['formatted_body'].startswith('<p><strong>OK</strong>')
    assert payloads[0]['body']=='OK ✅'


def test_preview_is_authenticated_and_uses_same_renderer():
    with TestClient(app) as client:
        data={'message':'**OK**','message_format':'markdown'}
        assert client.post('/api/matrix/preview',json=data).status_code==401
        assert client.post('/api/login',json={'username':'admin','password':'test-admin-password-over-12'}).status_code==200
        headers={'X-CSRF-Token':client.cookies['origami_csrf']}
        res=client.post('/api/matrix/preview',headers=headers,json=data)
        assert res.status_code==200
        assert res.json()==matrix_format.message_content('**OK**','markdown')
