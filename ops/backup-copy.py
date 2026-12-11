"""Copy encrypted archives to a fixed mounted NFS share; no web-supplied paths."""
import hashlib
import os
import re
import sqlite3
import tempfile
from pathlib import Path
from datetime import datetime, timezone

DEST=Path('/mnt/origamitasks-backups')
NAME=re.compile(r'origami-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\.fernet')

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')

def mounted_nfs():
    # Require the exact mount point, not just a writable local directory.
    if DEST.is_symlink(): return False
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        left,_,right=line.partition(' - ')
        fields=left.split()
        if len(fields)>4 and fields[4]==str(DEST) and right.split()[0] in ('nfs','nfs4'):
            return True
    return False

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.digest()

def copy_archive(root,name):
    if not NAME.fullmatch(name): raise ValueError('Nom invalide')
    if not mounted_nfs(): raise ValueError('Montage NFS absent')
    src=root/'data/secure-backups'/name
    dst=DEST/name
    if src.is_symlink() or not src.is_file(): raise ValueError('Archive absente')
    if dst.is_symlink(): raise ValueError('Destination non sûre')
    if dst.exists():
        if digest(src)!=digest(dst): raise ValueError('Archive distante différente')
        return
    fd,temp=tempfile.mkstemp(prefix='.origami-',dir=DEST)
    try:
        with os.fdopen(fd,'wb') as out,src.open('rb') as inp:
            for chunk in iter(lambda:inp.read(1024*1024),b''): out.write(chunk)
            out.flush();os.fsync(out.fileno())
        if digest(src)!=digest(Path(temp)): raise ValueError('Contrôle SHA-256 en échec')
        if not mounted_nfs(): raise ValueError('Montage NFS perdu')
        # Publish without overwriting existing files.
        os.link(temp,dst)
    finally:
        Path(temp).unlink(missing_ok=True)

def tick(root):
    (root/'data/backup-copy-heartbeat').touch()
    con=sqlite3.connect(root/'data/origamitasks.db',timeout=5)
    try:
        if not con.execute('SELECT enabled FROM backup_external WHERE id=1').fetchone()[0]: return
        con.execute('BEGIN IMMEDIATE')
        row=con.execute("SELECT archive FROM backup_copies WHERE status IN ('queued','running') ORDER BY updated_at LIMIT 1").fetchone()
        if not row: return
        name=row[0]
        con.execute("UPDATE backup_copies SET status='running',updated_at=? WHERE archive=?",(now(),name));con.commit()
        try: copy_archive(root,name)
        except Exception as exc:
            status='failed';message=str(exc) if isinstance(exc,ValueError) else type(exc).__name__
        else: status='success';message='Copie NFS vérifiée SHA-256'
        con.execute('UPDATE backup_copies SET status=?,message=?,updated_at=? WHERE archive=?',(status,message,now(),name));con.commit()
    finally: con.close()

if __name__=='__main__':
    import sys
    tick(Path(sys.argv[1]).resolve())
