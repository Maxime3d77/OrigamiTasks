"""Safety regression tests for PRA role decisions (no real PVE API)."""
import pytest
from app.pra_authority import (
    PRAError, Phase, Protection, PromotionEvidence,
    override_request_allowed, promote, start_allowed,
)


@pytest.fixture
def protection():
    return Protection("vm-site-a-100", "cluster-a-test", 100, "cluster-b-test", 900100, "cluster-a-test",
                      phase=Phase.READY)


def evidence(p, **changes):
    params = dict(witness_quorum=True, old_master_fenced=True,
                  destination_copy_verified=True, replication_stopped=True,
                  independent_witness=True, current_epoch=p.epoch,
                  generation="generation-7")
    params.update(changes)
    return PromotionEvidence(**params)


def test_standby_never_starts(protection):
    assert not start_allowed(protection, "cluster-b-test", 1, True, True)
    assert start_allowed(protection, "cluster-a-test", 1, True, True)
    assert not start_allowed(protection, "cluster-a-test", 1, True, False)
    assert not start_allowed(protection, "cluster-a-test", 1, False, True)


def test_migration_within_cluster_keeps_master(protection):
    assert protection.node_moved("cluster-a-test", "node-a01") == protection


@pytest.mark.parametrize("missing", [
    "witness_quorum", "old_master_fenced", "destination_copy_verified",
    "replication_stopped", "independent_witness",
])
def test_no_promotion_without_evidence(protection, missing):
    with pytest.raises(PRAError):
        promote(protection, "cluster-b-test", evidence(protection, **{missing: False}))


def test_stale_epoch_rejected(protection):
    with pytest.raises(PRAError):
        promote(protection, "cluster-b-test", evidence(protection, current_epoch=0))


def test_failover_and_failback_require_new_fence(protection):
    switched = promote(protection, "cluster-b-test", evidence(protection))
    assert switched.epoch == 2
    assert switched.master_cluster_id == "cluster-b-test"
    assert not start_allowed(switched, "cluster-a-test", 1, True, True)
    assert start_allowed(switched, "cluster-b-test", 2, True, True)
    with pytest.raises(PRAError):
        promote(switched, "cluster-a-test", evidence(switched, old_master_fenced=False))
    returned = promote(switched, "cluster-a-test", evidence(switched, generation="generation-8"))
    assert returned.epoch == 3
    assert returned.master_cluster_id == "cluster-a-test"


def test_manual_override_is_not_unsafe_bypass():
    assert not override_request_allowed(True, "incident", "INC-1", False, True)
    assert not override_request_allowed(True, "incident", "INC-1", True, False)
    assert override_request_allowed(True, "incident", "INC-1", True, True)
