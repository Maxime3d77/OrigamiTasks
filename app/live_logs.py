"""Short-lived, bounded, thread-safe console snapshots for the single API worker."""
import threading
from .console_logs import ConsoleCapture, limit_text

LOCK = threading.Lock()
ACTIVE = {}
LIVE_BYTES = 128 * 1024


def begin(run_id, step, attempt):
    token = object()
    with LOCK:
        ACTIVE[run_id] = (token, dict(step_id=step['id'], name=step['name'], attempt=attempt), bytearray())
    def append(data):
        if not data:
            return
        with LOCK:
            row = ACTIVE.get(run_id)
            if row and row[0] is token:
                row[2].extend(data)
                if len(row[2]) > LIVE_BYTES:
                    del row[2][:-LIVE_BYTES]
    def finish():
        with LOCK:
            row = ACTIVE.get(run_id)
            if row and row[0] is token:
                ACTIVE.pop(run_id, None)
    return append, finish


def snapshot(run_id):
    with LOCK:
        row=ACTIVE.get(run_id)
        if not row:
            return None
        return dict(row[1], output=bytes(row[2]).decode('utf-8',errors='replace'))


class StreamRedactor:
    """Never publish a possible partial vault secret across SSH chunk boundaries."""
    def __init__(self, secrets):
        import re
        values=sorted({v.encode('utf-8') for v in secrets.values()
                       if isinstance(v,str) and len(v)>=4},key=len,reverse=True)
        self.pattern=re.compile(b'|'.join(re.escape(v) for v in values)) if values else None
        self.overlap=max((len(v)-1 for v in values),default=0)
        self.pending=b''

    def feed(self,data=b'',final=False):
        data=self.pending+data
        if not self.pattern:
            self.pending=b''
            return data
        safe=len(data) if final else max(0,len(data)-self.overlap)
        chunks=[]
        pos=0
        for match in self.pattern.finditer(data):
            if match.start()>=safe:
                break
            chunks.append(data[pos:match.start()])
            chunks.append(b'[SECRET]')
            pos=match.end()
        end=max(pos,safe)
        chunks.append(data[pos:end])
        self.pending=data[end:]
        return b''.join(chunks)
