"""Retired disaster-recovery functions must not be callable after upgrade."""
from pathlib import Path
from app import db, agent_modules
from app.main import app

ROOT=Path(__file__).resolve().parents[1]


def test_only_orchestrator_routes_are_available():
    routes={getattr(route,'path','') for route in app.routes}
    assert '/api/jobs' in routes
    assert '/api/runs' in routes
    assert '/api/agents' in routes
    assert '/api/datacenters' in routes
    assert '/api/datacenters/{dc_id}/discover' in routes
    assert '/api/datacenters/{dc_id}/agents/deploy' in routes
    assert not any(route.startswith('/api/dr/') for route in routes)
    assert not any('dr-assessment' in route for route in routes)


def test_pra_page_and_replication_buttons_absent():
    js=(ROOT/'static/app.js').read_text(encoding='utf-8')
    html=(ROOT/'static/index.html').read_text(encoding='utf-8')
    assert 'VM protégées PRA' not in js+html
    assert 'protected-vms' not in js+html
    assert 'dr-vm-qmp-sync' not in js
    assert 'drSimulationForm' not in js
    assert 'Répliquer' not in js
    assert "function dashboardProxmox()" in js
    assert "function dashboardTasks()" in js
    assert "function dashboardAgents()" in js


def test_new_databases_no_longer_create_dr_tables():
    schema=db.SCHEMA
    assert 'CREATE TABLE IF NOT EXISTS dr_sites' not in schema
    assert 'CREATE TABLE IF NOT EXISTS dr_protected_vms' not in schema
    assert 'CREATE TABLE IF NOT EXISTS pra_lvm_lab_runs' not in schema
    assert 'DROP TABLE' not in schema
    assert 'CREATE TABLE IF NOT EXISTS jobs' in schema
    assert 'CREATE TABLE IF NOT EXISTS agents' in schema


def test_retired_agents_are_not_installed_or_scheduled():
    main=(ROOT/'app/main.py').read_text()
    scheduler=(ROOT/'app/scheduler.py').read_text()
    installer=(ROOT/'app/agents.py').read_text()
    assert 'pra_lvm_schedule.tick()' not in scheduler
    assert 'pra_live.initialize()' not in main
    assert 'origamitasks-agent-pra.service' not in installer
    assert not (ROOT/'agents/linux/pra_worker.py').exists()


def test_only_standard_and_proxmox_roles_remain():
    assert agent_modules.parse('{"standard":true,"proxmox":true,"pra":true}') == {
        'standard':True,'proxmox':True}
    assert set(agent_modules.DEFAULT)=={'standard','proxmox'}
