from app import config, console_logs, executor


def test_large_console_capture_preserves_complete_megabyte():
    log=b'TASK example\n'*100000+b'PLAY RECAP\nfailed=1\n'
    capture=console_logs.ConsoleCapture(config.MAX_ANSIBLE_LOG_BYTES)
    for i in range(0,len(log),65536):
        capture.append(log[i:i+65536])
    assert capture.text()==log.decode()
    assert executor.scrub(capture.text(),{},config.MAX_ANSIBLE_LOG_BYTES)==log.decode()


def test_bounded_capture_preserves_tail_and_redacts():
    c=console_logs.ConsoleCapture(1024)
    c.append(b'BEGIN\n'+b'x'*3000)
    c.append(b'\nPLAY RECAP failed=1 secret-value')
    text=executor.scrub(c.text(),{'password':'secret-value'},1024)
    assert text.startswith('BEGIN')
    assert 'PLAY RECAP failed=1 [SECRET]' in text
    assert console_logs.MARKER in text
    assert len(text.encode())<=1024


def test_full_console_download_and_preview_access(monkeypatch):
    from app import db, engine, security
    from app.main import app
    from fastapi.testclient import TestClient
    db.initialize()
    log='TASK example\n'*100000+'PLAY RECAP\nfailed=1\n'
    with db.session() as con:
        run_id=con.execute(
            "INSERT INTO runs (job_name,steps_snapshot,status,trigger,requested_by,queued_at) VALUES (?,?,?,?,?,?)",
            ('Console test','[]','failed','manual','test',db.now())).lastrowid
    try:
        engine.record_step(run_id,{'id':'deploy','name':'Deploy','type':'ansible'},'failed',2,log)
        with db.session() as con:
            step_id=con.execute('SELECT id FROM step_runs WHERE run_id=?',(run_id,)).fetchone()[0]
        client=TestClient(app)
        url=f'/api/runs/{run_id}/steps/{step_id}/log'
        assert client.get(url).status_code==401
        monkeypatch.setattr(security,'require',lambda *a,**kw:{'role':'viewer','groups_json':[]})
        assert client.get(url).status_code==403
        monkeypatch.setattr(security,'require',lambda *a,**kw:{'role':'admin'})
        preview=client.get(f'/api/runs/{run_id}?preview=true').json()['steps'][0]
        assert preview['output_preview']
        assert preview['output_bytes']==len(log.encode())
        assert 'PLAY RECAP' in preview['output']
        response=client.get(url)
        assert response.text==log
        assert response.headers['content-disposition'].startswith('attachment;')
        assert client.get(url+'?inline=true').headers['content-disposition'].startswith('inline;')
        assert client.get(f'/api/runs/{run_id}/steps/{step_id+999999}/log').status_code==404
    finally:
        with db.session() as con:
            con.execute('DELETE FROM runs WHERE id=?',(run_id,))
