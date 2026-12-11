from datetime import datetime, timezone
from app import planning

def test_forecast_order_and_bounds():
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    job=dict(id=1,name='Test',folder='General',enabled=1,next_run_at='2026-01-01T00:30:00+00:00',schedule_json=dict(mode='interval',every=30,unit='minutes'))
    once=dict(job,id=2,schedule_json=dict(mode='once'))
    result=planning.forecast([job,once,dict(job,id=3,enabled=0)],hours=2,now=now)
    assert result['total']==4
    assert [r['job_id'] for r in result['items']]==[1,2,1,1]
    assert [b['count'] for b in result['buckets']]==[2,2]
    assert not result['truncated']
    assert planning.forecast([job],hours=2,now=now,limit=1)['truncated']

def test_overdue_not_replayed():
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    job=dict(id=1,name='Test',folder='General',enabled=1,next_run_at='2025-12-01T00:00:00+00:00',schedule_json=dict(mode='interval',every=1,unit='hours'))
    result=planning.forecast([job],hours=2,now=now)
    assert result['total']==2
    assert result['overdue']==1
