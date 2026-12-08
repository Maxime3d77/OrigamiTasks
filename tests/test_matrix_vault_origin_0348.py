"""Matrix homeservers are authorized per admin-created encrypted vault profile.

No env host list, no external infrastructure: test uses fake HTTP(S).
"""
import pytest
from fastapi.testclient import TestClient

from app import connections, db, executor, integrations, security, connection_tests
from app.main import app


def test_vault_authorizes_matrix_example_org_for_whoami_room_and_send(monkeypatch):
    calls = []

    class Response:
        status_code = 200
        def __init__(self, value):
            self.value = value
        def json(self):
            return self.value
        def raise_for_status(self):
            return None

    class HTTP:
        def __init__(self, **kwargs):
            assert kwargs["trust_env"] is False
            assert kwargs["follow_redirects"] is False
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def get(self, url, headers):
            calls.append(("GET", url, headers["Authorization"]))
            assert url.startswith("https://matrix.example.org/_matrix/client/v3/")
            if url.endswith("/account/whoami"):
                return Response({"user_id":"@bot:matrix.example.org"})
            assert "/state/m.room.member/" in url
            return Response({"membership":"join"})
        def put(self, url, headers, json):
            calls.append(("PUT", url, headers["Authorization"]))
            assert url.startswith("https://matrix.example.org/_matrix/client/v3/")
            assert json == {"msgtype":"m.text","body":"Test Matrix console"}
            return Response({"event_id":"$test:matrix.example.org"})

    monkeypatch.setattr(connection_tests.httpx, "Client", HTTP)
    with TestClient(app) as client:
        assert client.post("/api/login", json={
            "username":"admin","password":"test-admin-password-over-12"
        }).status_code == 200
        h = {"X-CSRF-Token":client.cookies["origami_csrf"]}
        profile = {"homeserver":"https://matrix.example.org","token":"matrix-secret-ci"}
        created = client.post("/api/credentials",headers=h,json={
            "name":"CI Matrix console profile","kind":"matrix","payload":profile
        })
        assert created.status_code == 200, created.text
        ident = created.json()["id"]
        try:
            listing = client.get("/api/credentials").json()["items"]
            row = next(item for item in listing if item["id"] == ident)
            assert row["kind"] == "matrix"
            assert row["public"]["homeserver"] == "https://matrix.example.org"
            assert "matrix-secret-ci" not in client.get("/api/credentials").text
            with db.session() as con:
                encrypted = con.execute(
                    "SELECT encrypted_payload FROM credentials WHERE id=?",(ident,)
                ).fetchone()["encrypted_payload"]
                assert "matrix-secret-ci" not in encrypted
                assert security.decrypt(encrypted)["token"] == "matrix-secret-ci"
            verified = client.post("/api/credentials/"+str(ident)+"/test",
                                   headers=h,json={"options":{
                                       "check_room":True,"send_message":True,
                                       "confirm_send":True,"room_id":"!room:matrix.example.org",
                                       "message":"Test Matrix console"}})
            assert verified.status_code == 200, verified.text
            assert verified.json()["ok"] is True
            assert len(calls) == 3
            assert [v[0] for v in calls] == ["GET","GET","PUT"]
            assert all(v[2] == "Bearer matrix-secret-ci" for v in calls)
            # A user-authored step cannot redirect the same token elsewhere.
            with pytest.raises(executor.StepError,match="Matrix"):
                executor.execute({"id":"matrix1","name":"Unsafe override","type":"matrix",
                                  "config":{
                                      "credential_id":ident,
                                      "homeserver":"https://other-matrix.example.org",
                                      "room_id":"!room:matrix.example.org",
                                      "message":"Ne jamais envoyer"}},
                                 {"run_id":42,"variables":{},"steps":{}})
            assert len(calls) == 3
            # Admin may change the URL from the console, with no env edit.
            edited=client.put("/api/credentials/"+str(ident),headers=h,json={
                "name":"CI Matrix console profile","kind":"matrix",
                "payload":{"homeserver":"https://matrix-new.example.org"}
            })
            assert edited.status_code == 200,edited.text
            with db.session() as con:
                val=security.decrypt(con.execute(
                    "SELECT encrypted_payload FROM credentials WHERE id=?",(ident,)
                ).fetchone()["encrypted_payload"])
                assert val["homeserver"] == "https://matrix-new.example.org"
                assert val["token"] == "matrix-secret-ci"
            assert integrations.matrix_origin(val["homeserver"]) == "https://matrix-new.example.org"
        finally:
            assert client.delete("/api/credentials/"+str(ident),headers=h).status_code==200


def test_matrix_origin_rejects_unsafe_urls_and_malformed_origins():
    assert integrations.matrix_origin("https://MATRIX.EXAMPLE.ORG:443/") == "https://matrix.example.org"
    assert integrations.matrix_origin("https://matrix.example.org:8448") == "https://matrix.example.org:8448"
    for url in [
        "http://matrix.example.org",
        "https://matrix.example.org/path",
        "https://matrix.example.org/?next=evil",
        "https://bot:token@matrix.example.org",
        "https://localhost",
        "https://127.0.0.1",
        "https://169.254.169.254",
        "https://0.0.0.0",
        "https://metadata.google.internal",
        "https://matrix.example.org:8006",
    ]:
        with pytest.raises(integrations.IntegrationError):
            integrations.matrix_origin(url)
        with pytest.raises(connections.ConnectionError):
            connections.normalize("matrix",{"homeserver":url,"token":"token"},is_new=True)


def test_matrix_message_must_match_saved_vault_origin(monkeypatch):
    calls=[]
    class HTTP:
        def __init__(self,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def put(self,*args,**kwargs):
            calls.append(args)
            raise AssertionError("Should never issue HTTP for mismatched origin")
    monkeypatch.setattr(integrations.httpx, "Client", HTTP)
    cred={"token":"bot-token","homeserver":"https://matrix.example.org"}
    opts={"homeserver":"https://evil.example.org","room_id":"!room:matrix.example.org",
          "message":"secret"}
    with pytest.raises(integrations.IntegrationError,match="Homeserver différent"):
        integrations.matrix_message(opts,cred,1,"step",10)
    with pytest.raises(integrations.IntegrationError,match="coffre"):
        integrations.matrix_message(opts,{"token":"bot-token"},1,"step",10)
    assert not calls
