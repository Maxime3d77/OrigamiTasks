"""Bounded console capture preserving the beginning and the diagnostic tail."""
from . import config

MARKER = '\n[OrigamiTasks : journal tronqué, partie centrale omise]\n'


class ConsoleCapture:
    def __init__(self, budget):
        self.budget = budget
        self.head = bytearray()
        self.tail = bytearray()
        self.truncated = False

    def append(self, data):
        if not self.truncated and len(self.head) + len(data) <= self.budget:
            self.head.extend(data)
            return
        if not self.truncated:
            data = bytes(self.head) + data
            self.head = bytearray(data[:self.budget//2])
            self.tail = bytearray(data[-(self.budget-self.budget//2):])
            self.truncated = True
        else:
            self.tail.extend(data)
            keep = self.budget-self.budget//2
            if len(self.tail)>keep:
                del self.tail[:-keep]

    def text(self):
        if not self.truncated:
            return self.head.decode('utf-8',errors='replace')
        return self.head.decode('utf-8',errors='replace')+MARKER+self.tail.decode('utf-8',errors='replace')


def limit_text(value, budget):
    raw = str(value).encode('utf-8')
    if len(raw)<=budget:
        return str(value)
    marker=MARKER.encode('utf-8')
    size=max(0,budget-len(marker))
    front=size//2
    back=size-front
    return raw[:front].decode('utf-8',errors='ignore')+MARKER+(raw[-back:].decode('utf-8',errors='ignore') if back else '')


def budget_for(kind):
    return config.MAX_ANSIBLE_LOG_BYTES if kind in ('ansible','ssh') else config.MAX_LOG_BYTES
