"""Data adapter regression: JSON, CSV, bounds, and workflow interoperability."""
import json

import pytest

from app import data_tasks, executor, engine
from app.main import VALID_TYPES, validate_job


def task(action, source, **other):
    return data_tasks.execute({"action":action,"input":source,**other})


def test_json_selection_and_pretty_format():
    value='{"items":[{"name":"a"},{"name":"éclair"}],"ok":true}'
    assert task("json_select",value,path="items.1.name")=='"éclair"'
    assert json.loads(task("json_pretty",value))["items"][0]["name"]=="a"
    assert task("json_select",value,path="ok")=="true"


def test_csv_roundtrip_quoting_unicode_and_delimiters():
    source='name;comment\n"équipe";"one; two"\n"ops";"multi\nline"\n'
    records=json.loads(task("csv_to_json",source,delimiter="semicolon"))
    assert records==[{"name":"équipe","comment":"one; two"},
                     {"name":"ops","comment":"multi\nline"}]
    output=task("json_to_csv",json.dumps(records),delimiter="semicolon")
    assert json.loads(task("csv_to_json",output,delimiter="semicolon"))==records


def test_rejects_malformed_input_and_unsafe_paths():
    with pytest.raises(data_tasks.DataTaskError,match="JSON invalide"):
        task("json_pretty","{broken")
    with pytest.raises(data_tasks.DataTaskError,match="Index"):
        task("json_select",'{"items":[]}',path="items.0")
    with pytest.raises(data_tasks.DataTaskError,match="Chemin"):
        task("json_select",'{"ok":1}',path="ok.__class__.[0]")
    with pytest.raises(data_tasks.DataTaskError,match="CSV"):
        task("csv_to_json","a,b\n1,2,3")
    with pytest.raises(data_tasks.DataTaskError,match="imbriquées"):
        task("json_to_csv",'[{"x":{"unsafe":1}}]')
    with pytest.raises(data_tasks.DataTaskError,match="100 Ko"):
        task("json_pretty","a" * 100001)
    with pytest.raises(data_tasks.DataTaskError,match="1000 lignes"):
        task("csv_to_json","x\n"+"1\n"*1001)


def test_api_accepts_real_data_step_but_rejects_unknown_action():
    assert "data" in VALID_TYPES
    job={"name":"CSV parser","enabled":True,"steps_json":[
        {"id":"data1","name":"Convertir un CSV","type":"data","retries":0,
         "config":{"action":"csv_to_json","input":"a,b\n1,2"}}]}
    assert validate_job(job)["steps_json"]
    job["steps_json"][0]["config"]["action"]="eval_python"
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        validate_job(job)
    assert exc.value.status_code==422


def test_step_output_reusable_in_next_step(monkeypatch):
    monkeypatch.setattr(engine,"record_step",lambda *a,**kw:None)
    steps=[
      {"id":"parse","name":"CSV vers JSON","type":"data",
       "config":{"action":"csv_to_json","input":"name,score\nAlice,9"}},
      {"id":"pick","name":"Lire la valeur","type":"data",
       "config":{"action":"json_select","input":"{{ steps.parse.output }}","path":"0.score"}}
    ]
    status,error=engine.run_graph(steps,123)
    assert (status,error)==("success","")
    ctx={"run_id":123,"steps":{"parse":{"output":'[{"score":"9"}]'}},
         "variables":{}}
    result=executor.execute(steps[1],ctx)
    assert result["status"]=="success" and result["output"]=='"9"'
