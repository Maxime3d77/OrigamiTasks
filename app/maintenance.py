"""Fail-closed restore barrier shared by HTTP handlers and queue consumers."""
from . import config

def restoring():
    return (config.DATA/'restore-request.json').exists() or (config.DATA/'restore-rollback.db').exists()
