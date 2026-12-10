from app import db, workflow_versions

def test_revision_snapshot_and_deduplication():
    db.initialize()
    with db.session() as con:
        cur=con.execute("INSERT INTO jobs(name,created_by,created_at,updated_at) VALUES (?,?,?,?)",('Version test','test',db.now(),db.now()))
        jid=cur.lastrowid
        try:
            job=db.obj(con.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone(),'tags_json','steps_json','schedule_json','notification_json','acl_json')
            assert workflow_versions.record(con,job,'test')==1
            assert workflow_versions.record(con,job,'test')==1
            job['name']='Changed'
            assert workflow_versions.record(con,job,'test')==2
            assert 'acl_json' not in workflow_versions.snapshot(job)
        finally:
            con.execute('DELETE FROM jobs WHERE id=?',(jid,))
