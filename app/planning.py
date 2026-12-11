"""Read-only bounded forecast of time-based workflow occurrences."""
from datetime import datetime, timezone, timedelta
from heapq import heappush, heappop
from . import scheduler

MAX_OCCURRENCES=20000

def forecast(jobs, hours=24, now=None, limit=MAX_OCCURRENCES):
    now=now or datetime.now(timezone.utc)
    end=now+timedelta(hours=hours)
    heap=[]; errors=0
    for job in jobs:
        if not job['enabled'] or not job.get('next_run_at'):
            continue
        try:
            mode=scheduler.schedule_mode(job['schedule_json'])
            if mode not in ('cron','interval','once'):
                continue
            at=datetime.fromisoformat(job['next_run_at'])
            if at.tzinfo is None: raise ValueError('UTC required')
            at=at.astimezone(timezone.utc)
            if at<end:
                heappush(heap,(max(at,now),job['id'],at,job))
        except (ValueError,TypeError,OverflowError):
            errors+=1
    rows=[]; buckets=[0]*hours; overdue=0
    while heap and len(rows)<limit:
        at,jid,original,job=heappop(heap)
        mode=scheduler.schedule_mode(job['schedule_json'])
        late=original<now
        rows.append(dict(job_id=jid,name=job['name'],folder=job['folder'],mode=mode,
                         scheduled_at=original.isoformat(),overdue=late))
        buckets[int((at-now).total_seconds()//3600)]+=1
        overdue+=int(late)
        if mode=='once': continue
        try:
            nxt=scheduler.check_schedule(job['schedule_json'],after=at)
            if nxt:
                following=datetime.fromisoformat(nxt)
                if following<=at: raise ValueError('Non-monotonic schedule')
                if following<end: heappush(heap,(following,jid,following,job))
        except (ValueError,TypeError,OverflowError):
            errors+=1
    return dict(items=rows,buckets=[dict(start=(now+timedelta(hours=i)).isoformat(),count=n) for i,n in enumerate(buckets)],
                truncated=bool(heap),errors=errors,overdue=overdue,total=len(rows),start=now.isoformat(),end=end.isoformat())
