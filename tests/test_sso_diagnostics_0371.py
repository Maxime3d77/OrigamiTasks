import httpx
import jwt
from app import sso

def test_safe_diagnostics():
    req=httpx.Request('POST','https://identity.example.org/token?secret=private')
    resp=httpx.Response(401,request=req,text='private-token')
    exc=httpx.HTTPStatusError('private-secret',request=req,response=resp)
    message=sso.diagnostic(exc)
    assert '401' in message and 'private' not in message
    assert 'private' not in sso.diagnostic(jwt.InvalidAudienceError('private-token'))
    assert 'private' not in sso.diagnostic(ValueError('private-token'))
    assert 'groupes' in sso.diagnostic(sso.SSOError('Claim de groupes absent ou invalide'))
