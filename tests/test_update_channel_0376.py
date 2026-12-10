import importlib.util
import sqlite3
from pathlib import Path
from app import db, main, config

def test_channel_defaults_and_persistence(monkeypatch):
    monkeypatch.setattr(config,'GIT_BRANCH','dev')
    with sqlite3.connect(':memory:') as con:
        con.row_factory=sqlite3.Row
        con.execute("CREATE TABLE update_channel(id INTEGER PRIMARY KEY, branch TEXT)")
        assert main.selected_update_branch(con)=='dev'
        con.execute("INSERT INTO update_channel VALUES(1,'main')")
        assert main.selected_update_branch(con)=='main'

def test_host_worker_reads_channel(tmp_path):
    path=Path(__file__).resolve().parents[1]/'ops'/'update-worker.py'
    spec=importlib.util.spec_from_file_location('update_worker_test',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (tmp_path/'data').mkdir()
    with sqlite3.connect(tmp_path/'data'/'origamitasks.db') as con:
        con.execute("CREATE TABLE update_channel(id INTEGER PRIMARY KEY, branch TEXT)")
        assert module.selected_branch(tmp_path,'dev')=='dev'
        con.execute("INSERT INTO update_channel VALUES(1,'main')")
    assert module.selected_branch(tmp_path,'dev')=='main'
