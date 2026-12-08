from fastapi.testclient import TestClient
from app import db
from app.main import app


def test_run_pagination_filters_before_limit():
    with TestClient(app) as client:
        assert client.post('/api/login',json={'username':'admin','password':'test-admin-password-over-12'}).status_code==200
        with db.session() as con:
            for i in range(35):
                con.execute("INSERT INTO runs (job_name,steps_snapshot,status,trigger,requested_by,queued_at) VALUES (?,?,?,?,?,?)",('Pagination regression','[]','success' if i%2 else 'failed','manual','test',db.now()))
        try:
            q={'q':'Pagination regression','page_size':15,'status':'failed','sort':'date_asc'}
            one=client.get('/api/runs',params=q).json()
            two=client.get('/api/runs',params=dict(q,page=2)).json()
            assert one['total']==18 and one['pages']==2
            assert len(one['items'])==15 and len(two['items'])==3
            assert one['items'][-1]['id']<two['items'][0]['id']
            assert client.get('/api/runs',params={'page_size':16}).status_code==422
        finally:
            with db.session() as con:
                con.execute("DELETE FROM runs WHERE job_name=?",('Pagination regression',))
