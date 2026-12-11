from datetime import datetime, timezone
from app import backups, config, db

def test_next_occurrence_timezone_and_dst():
    assert backups.next_occurrence('02:00','Europe/Paris',datetime(2026,12,11,0,0,tzinfo=timezone.utc))=='2026-12-11T01:00:00+00:00'
    assert backups.next_occurrence('02:30','Europe/Paris',datetime(2026,3,29,0,0,tzinfo=timezone.utc))=='2026-03-29T01:00:00+00:00'

def test_schedule_and_retention(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'DATA',tmp_path)
    monkeypatch.setattr(config,'DB',tmp_path/'origamitasks.db')
    monkeypatch.setattr(config,'TRANSFER_ROOT',tmp_path/'transfers')
    db.initialize()
    assert not backups.settings()['enabled']
    backups.save_settings(dict(enabled=True,local_time='02:00',timezone='Europe/Paris',retention=1))
    names=['origami-20261210T010000Z-000000000001.fernet','origami-20261211T010000Z-000000000002.fernet','origami-20261209T010000Z-000000000003.fernet']
    for name in names: (backups.directory()/name).write_bytes(b'test')
    backups.record_event('scheduled','success',names[0])
    backups.record_event('scheduled','success',names[1])
    backups.record_event('manual','success',names[2])
    backups.prune(1)
    assert not (backups.directory()/names[0]).exists()
    assert (backups.directory()/names[1]).exists()
    assert (backups.directory()/names[2]).exists()
    with db.session() as con:
        con.execute("UPDATE backup_schedule SET next_at='2000-01-01T00:00:00+00:00'")
    calls=[]
    def create(trigger):
        calls.append(trigger)
        return names[1]
    monkeypatch.setattr(backups,'create',create)
    backups.tick()
    backups.tick()
    assert calls==['scheduled']
    assert backups.settings()['last_status']=='success'
