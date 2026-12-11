from app import config, db, maintenance, engine, scheduler, agent_updates, agent_deployments, backups

def test_restore_barrier_blocks_consumers(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    db.initialize()
    (tmp_path/'restore-request.json').write_text('{}')
    assert maintenance.restoring()
    assert engine.take() is None
    assert scheduler.tick() is None
    assert agent_updates.process_one() is False
    assert agent_deployments.process_one() is False
    assert backups.tick() is None
    (tmp_path/'restore-request.json').unlink()
    (tmp_path/'restore-rollback.db').touch()
    assert maintenance.restoring()
