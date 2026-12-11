"""Consistent, encrypted database exports; recovery key held separately."""
import os
import re
import sqlite3
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from secrets import token_hex
from cryptography.fernet import Fernet
from . import config, db

LOCK=threading.Lock()
NAME=re.compile(r'origami-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\.fernet')
MAX_BYTES=128*1024*1024

def directory():
    p=config.DATA/'secure-backups'
    p.mkdir(mode=0o700,parents=True,exist_ok=True)
    return p

def path_for(name):
    if not NAME.fullmatch(name):
        raise ValueError('Nom de sauvegarde invalide')
    p=directory()/name
    if p.is_symlink() or not p.is_file():
        raise FileNotFoundError(name)
    return p

def list_backups():
    return [{'name':p.name,'bytes':p.stat().st_size,
             'created_at':datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat()}
            for p in sorted(directory().iterdir(),reverse=True)
            if NAME.fullmatch(p.name) and not p.is_symlink() and p.is_file()]

def create():
    if not LOCK.acquire(blocking=False):
        raise ValueError('Une sauvegarde est déjà en cours')
    try:
        # Keep plaintext inside a private temporary directory and never serve it.
        with tempfile.TemporaryDirectory(prefix='backup-',dir=directory()) as tmp:
            snapshot=Path(tmp)/'snapshot.db'
            with db.session() as src:
                pages=src.execute('PRAGMA page_count').fetchone()[0]
                size=src.execute('PRAGMA page_size').fetchone()[0]
                if pages*size>MAX_BYTES:
                    raise ValueError('Base trop volumineuse pour cet export ; utiliser une sauvegarde hôte')
                dst=sqlite3.connect(snapshot)
                try:
                    src.backup(dst,pages=256)
                    if dst.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
                        raise ValueError('Contrôle SQLite en échec')
                finally:
                    dst.close()
            if snapshot.stat().st_size>MAX_BYTES:
                raise ValueError('Base trop volumineuse pour cet export')
            encrypted=Fernet(config.VAULT_KEY.encode()).encrypt(snapshot.read_bytes())
            name='origami-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+token_hex(6)+'.fernet'
            temp=Path(tmp)/'encrypted'
            with temp.open('xb') as stream:
                os.fchmod(stream.fileno(),0o600)
                stream.write(encrypted)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp,directory()/name)
            return name
    finally:
        LOCK.release()
