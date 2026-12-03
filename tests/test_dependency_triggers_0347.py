"""Event-based workflow dependencies: API validation, idempotency and safety."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db, dependencies, engine, scheduler
from app.main import app


def test_dependency_schedule_strict():
    valid={"mode":"dependency","source_job_id":12,"on_status":"success"}
    assert scheduler.check_schedule(valid) is None
    assert dependencies.settings(valid)==(12,"success")
    for bad in [
        {"mode":"dependency","source_job_id":0,"on_status":"success"},
        {"mode":"dependency","source_job_id":True,"on_status":"success"},
        {"mode":"dependency","source_job_id":"12","on_status":"success"},
        {"mode":"dependency","source_job_id":12,"on_status":"cancelled"},
    ]:
        with pytest.raises(ValueError):
            scheduler.check_schedule(bad)


def _create(con, name, schedule=None, *, enabled=1):
    return con.execute(
        "INSERT INTO jobs(name,steps_json,schedule_json,enabled,created_by,created_at,updated_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (name,"[]",json.dumps(schedule or {}),enabled,"ci",db.now(),db.now())
    ).lastrowid


def test_dependent_runs_once_with_atomic_completion_and_no_variable_leak(monkeypatch):
    db.initialize()
    with db.session() as con:
        con.execute("BEGIN IMMEDIATE")
        upstream=_create(con,"ci parent")
        child=_create(con,"ci dependent",{
            "mode":"dependency","source_job_id":upstream,"on_status":"success"
        })
        job=db.obj(con.execute("SELECT * FROM jobs WHERE id=?", (upstream,)).fetchone(),
                   "steps_json","notification_json")
    run_id=engine.enqueue(job,"manual","ci")
    try:
        monkeypatch.setattr(engine,"run_graph",lambda *a,**kw:("success",""))
        monkeypatch.setattr(engine.notifications,"send",lambda *a:("disabled",""))
        with db.session() as con:
            con.execute("UPDATE runs SET status='running' WHERE id=?",(run_id,))
            run=dict(con.execute("SELECT * FROM runs WHERE id=?",(run_id,)).fetchone())
        engine.process(run)
        engine.process(run)
        with db.session() as con:
            rows=con.execute("SELECT * FROM runs WHERE job_id=? AND source_run_id=?",
                             (child,run_id)).fetchall()
            assert len(rows)==1
            r=dict(rows[0])
            assert r["trigger"]=="dependency"
            assert r["status"]=="queued"
            assert r["requested_by"]=="scheduler"
            vars=json.loads(r["variables_json"])
            assert vars=={
                "dependency_source_job_id":upstream,
                "dependency_source_run_id":run_id,
                "dependency_source_status":"success",
            }
            assert db.obj(con.execute(
                "SELECT * FROM runs WHERE id=?",(run_id,)
            ).fetchone())["status"]=="success"
    finally:
        with db.session() as con:
            con.execute("DELETE FROM runs WHERE source_run_id=?",(run_id,))
            con.execute("DELETE FROM runs WHERE id=?",(run_id,))
            con.execute("DELETE FROM jobs WHERE id IN (?,?)",(child,upstream))


def test_failure_matching_disabled_and_orphan_guard():
    db.initialize()
    with db.session() as con:
        a=_create(con,"ci src")
        failure=_create(con,"ci on failure",{
            "mode":"dependency","source_job_id":a,"on_status":"failed"})
        disabled=_create(con,"ci disabled",{
            "mode":"dependency","source_job_id":a,"on_status":"failed"},enabled=0)
        source_run=con.execute(
            "INSERT INTO runs(job_id,job_name,steps_snapshot,trigger,requested_by,queued_at,status) "
            "VALUES(?,?,?,?,?,?,?)",
            (a,"ci src","[]","manual","ci",db.now(),"running")).lastrowid
    try:
        with db.session() as con:
            assert dependencies.enqueue_followups(
                con,source_run_id=source_run,source_job_id=a,status="success"
            )==0
            assert dependencies.enqueue_followups(
                con,source_run_id=source_run,source_job_id=a,status="failed"
            )==1
            assert dependencies.enqueue_followups(
                con,source_run_id=source_run,source_job_id=a,status="failed"
            )==0
            assert [r["job_id"] for r in con.execute(
                "SELECT job_id FROM runs WHERE source_run_id=?",(source_run,)
            ).fetchall()]==[failure]
            assert len(dependencies.referenced_by(con,a))==2
    finally:
        with db.session() as con:
            con.execute("DELETE FROM runs WHERE source_run_id=?",(source_run,))
            con.execute("DELETE FROM runs WHERE id=?",(source_run,))
            con.execute("DELETE FROM jobs WHERE id IN (?,?,?)",(disabled,failure,a))


def test_cycle_rejected_with_existing_source_and_no_unbounded_recursion():
    db.initialize()
    with db.session() as con:
        a=_create(con,"ci A")
        b=_create(con,"ci B",{
            "mode":"dependency","source_job_id":a,"on_status":"success"})
        c=_create(con,"ci C",{
            "mode":"dependency","source_job_id":b,"on_status":"success"})
        with pytest.raises(dependencies.DependencyError,match="Boucle"):
            dependencies.validate(con,{"mode":"dependency","source_job_id":c,
                                        "on_status":"success"},job_id=a)
        with pytest.raises(dependencies.DependencyError,match="lui-même"):
            dependencies.validate(con,{"mode":"dependency","source_job_id":a,
                                        "on_status":"success"},job_id=a)
        with pytest.raises(dependencies.DependencyError,match="inexistant"):
            dependencies.validate(con,{"mode":"dependency","source_job_id":999999999,
                                        "on_status":"success"},job_id=a)
        con.execute("DELETE FROM jobs WHERE id IN (?,?,?)",(c,b,a))


def test_api_creates_dependency_and_prevents_cycle_or_orphaning():
    with TestClient(app) as client:
        auth=client.post("/api/login",json={
            "username":"admin","password":"test-admin-password-over-12"
        })
        assert auth.status_code==200
        headers={"X-CSRF-Token":client.cookies["origami_csrf"]}
        payload={"name":"ci source api","steps_json":[],"schedule_json":{},
                 "enabled":True}
        upstream=client.post("/api/jobs",json=payload,headers=headers)
        assert upstream.status_code==200,upstream.text
        a=upstream.json()["id"]
        payload["name"]="ci child api"
        payload["schedule_json"]={
            "mode":"dependency","source_job_id":a,"on_status":"success"}
        downstream=client.post("/api/jobs",json=payload,headers=headers)
        assert downstream.status_code==200,downstream.text
        b=downstream.json()["id"]
        try:
            assert client.get(f"/api/jobs/{b}").json()["schedule_json"]["source_job_id"]==a
            payload["name"]="ci source api"
            payload["schedule_json"]["source_job_id"]=b
            assert client.put(f"/api/jobs/{a}",json=payload,headers=headers).status_code==422
            assert client.delete(f"/api/jobs/{a}",headers=headers).status_code==409
            payload["schedule_json"]["source_job_id"]=999999999
            assert client.put(f"/api/jobs/{a}",json=payload,headers=headers).status_code==422
        finally:
            assert client.delete(f"/api/jobs/{b}",headers=headers).status_code==200
            assert client.delete(f"/api/jobs/{a}",headers=headers).status_code==200


def test_ui_displays_source_and_status_and_no_pra():
    js=(Path(__file__).parents[1]/"static/app.js").read_text(encoding="utf-8")
    assert "job_dependency_source" in js
    assert "job_dependency_status" in js
    assert "mode==='dependency'" in js
    assert "VM protégées PRA" not in js
