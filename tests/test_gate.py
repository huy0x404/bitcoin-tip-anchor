from pathlib import Path
import json
import re
import pytest
from gltest.direct import VMContext, create_address, deploy_contract

SRC = Path(__file__).resolve().parents[1] / "contracts" / "bitcoin_tip_anchor.py"
OWNER = create_address("btc-owner")
OTHER = create_address("btc-other")
HASH = "000000000000000000010bd7de42cefa58699c821de6ba50c09624213e56991f"
OTHER_HASH = "000000000000000000010bd7de42cefa58699c821de6ba50c09624213e569921"


def dump(v) -> str:
    return json.dumps(v, sort_keys=True, separators=(",", ":"))


def fixture(height=981181, hash_value=HASH, mempool_height=None, mempool_hash=None):
    if mempool_height is None:
        mempool_height = height
    if mempool_hash is None:
        mempool_hash = hash_value
    bc = {
        "hash": hash_value,
        "time": 1797948618,
        "block_index": height,
        "height": height,
        "txIndexes": [1234567890123456, 987654321098765],
    }
    return bc, str(mempool_hash), str(mempool_height)


def urls():
    return (
        "https://blockchain.info/latestblock",
        "https://mempool.space/api/blocks/tip/hash",
        "https://mempool.space/api/blocks/tip/height",
    )


def feed(vm, bc, m_hash, m_height, bc_status=200, hash_status=200, height_status=200):
    vm.clear_mocks()
    b_url, h_url, n_url = urls()
    vm.mock_web("^" + re.escape(b_url) + "$", {"status": bc_status, "body": dump(bc)})
    vm.mock_web("^" + re.escape(h_url) + "$", {"status": hash_status, "body": m_hash})
    vm.mock_web("^" + re.escape(n_url) + "$", {"status": height_status, "body": m_height})


@pytest.fixture
def node():
    vm = VMContext()
    vm.check_pickling = True
    with vm.activate(), vm.prank(OWNER):
        yield vm, deploy_contract(SRC, vm, 0)


def test_happy_path_anchors_tip_and_validator_agrees(node):
    vm, c = node
    feed(vm, *fixture())
    first = c.anchor()
    decision = json.loads(first)["decision"]
    assert decision["admitted"] is True and decision["agreed"] is True and decision["reason"] == ""
    assert decision["blockchain"] == decision["mempool"]
    assert decision["blockchain"]["height"] == 981181
    assert c.current() == first and c.anchor_record(1) == first
    assert vm.run_validator() is True


def test_hash_mismatch_is_auditable(node):
    vm, c = node
    feed(vm, *fixture(mempool_hash=OTHER_HASH))
    decision = json.loads(c.anchor())["decision"]
    assert decision["admitted"] is False and decision["agreed"] is False
    assert decision["reason"] == "tip_mismatch"
    assert c.current() == ""
    assert vm.run_validator() is True


def test_height_mismatch_is_auditable(node):
    vm, c = node
    feed(vm, *fixture(mempool_height=981180))
    decision = json.loads(c.anchor())["decision"]
    assert decision["admitted"] is False and decision["reason"] == "tip_mismatch"
    assert c.current() == ""
    assert vm.run_validator() is True


def test_below_min_height_is_auditable():
    vm = VMContext()
    vm.check_pickling = True
    with vm.activate(), vm.prank(OWNER):
        c = deploy_contract(SRC, vm, 999_999)
        feed(vm, *fixture())
        decision = json.loads(c.anchor())["decision"]
        assert decision["agreed"] is True and decision["admitted"] is False
        assert decision["reason"] == "below_min_height"
        assert c.current() == ""
        assert vm.run_validator() is True


def test_validator_ignores_txindexes_time_and_key_order(node):
    vm, c = node
    feed(vm, *fixture())
    first = json.loads(c.anchor())["decision"]
    bc, m_hash, m_height = fixture()
    bc["time"] = 1
    bc["txIndexes"] = list(range(100))
    bc["extra"] = "noise"
    reordered = {k: bc[k] for k in reversed(list(bc.keys()))}
    feed(vm, reordered, "\n" + m_hash + "\n", m_height)
    assert vm.run_validator(leader_result=dump(first)) is True


@pytest.mark.parametrize("mutation", [
    ("admitted", False),
    ("agreed", False),
    ("reason", "tip_mismatch"),
    ("min_height", 100),
])
def test_validator_rejects_changed_top_level(node, mutation):
    vm, c = node
    feed(vm, *fixture())
    first = json.loads(c.anchor())["decision"]
    bad = json.loads(dump(first))
    bad[mutation[0]] = mutation[1]
    assert vm.run_validator(leader_result=dump(bad)) is False


@pytest.mark.parametrize("source,field,value", [
    ("blockchain", "hash", OTHER_HASH),
    ("blockchain", "height", 981180),
    ("mempool", "hash", OTHER_HASH),
    ("mempool", "height", 981180),
])
def test_validator_rejects_tip_changes(node, source, field, value):
    vm, c = node
    feed(vm, *fixture())
    first = json.loads(c.anchor())["decision"]
    bad = json.loads(dump(first))
    bad[source][field] = value
    assert vm.run_validator(leader_result=dump(bad)) is False


def test_validator_rejects_live_tip_advance(node):
    vm, c = node
    feed(vm, *fixture())
    c.anchor()
    feed(vm, *fixture(height=981182))
    assert vm.run_validator() is False


@pytest.mark.parametrize("bad", [
    "bc_500", "hash_500", "height_500", "bad_json", "duplicate_key",
    "bad_hash", "bad_height", "index_mismatch", "oversized",
])
def test_bad_indexer_reverts_without_receipt(node, bad):
    vm, c = node
    bc, m_hash, m_height = fixture()
    if bad == "bad_json":
        bc = None
        feed(vm, bc, m_hash, m_height)
        vm.clear_mocks()
        b_url, h_url, n_url = urls()
        vm.mock_web("^" + re.escape(b_url) + "$", {"status": 200, "body": "{broken"})
        vm.mock_web("^" + re.escape(h_url) + "$", {"status": 200, "body": m_hash})
        vm.mock_web("^" + re.escape(n_url) + "$", {"status": 200, "body": m_height})
    elif bad == "duplicate_key":
        feed(vm, bc, m_hash, m_height)
        vm.clear_mocks()
        b_url, h_url, n_url = urls()
        vm.mock_web("^" + re.escape(b_url) + "$", {"status": 200, "body": dump(bc)[:-1] + ',"height":1}'})
        vm.mock_web("^" + re.escape(h_url) + "$", {"status": 200, "body": m_hash})
        vm.mock_web("^" + re.escape(n_url) + "$", {"status": 200, "body": m_height})
    elif bad == "bad_hash":
        feed(vm, bc, "zz" + HASH[2:], m_height)
    elif bad == "bad_height":
        feed(vm, bc, m_hash, "not-a-height")
    elif bad == "index_mismatch":
        bc["block_index"] += 1
        feed(vm, bc, m_hash, m_height)
    elif bad == "oversized":
        bc["padding"] = "x" * 262_145
        feed(vm, bc, m_hash, m_height)
    else:
        feed(vm, bc, m_hash, m_height,
             bc_status=500 if bad == "bc_500" else 200,
             hash_status=500 if bad == "hash_500" else 200,
             height_status=500 if bad == "height_500" else 200)
    with vm.expect_revert():
        c.anchor()
    assert c.current() == "" and c.anchor_record(1) == ""


def test_owner_only_and_monotonic_receipts(node):
    vm, c = node
    with vm.prank(OTHER), vm.expect_revert("Only the owner"):
        c.anchor()
    feed(vm, *fixture())
    first = c.anchor()
    second = c.anchor()
    assert first != second and json.loads(second)["number"] == 2
    assert c.current() == second and c.anchor_record(1) == first


def test_empty_deploy_args_use_default_policy():
    vm = VMContext()
    vm.check_pickling = True
    owner = create_address("btc-default-owner")
    with vm.activate(), vm.prank(owner):
        c = deploy_contract(SRC, vm, "")
        assert json.loads(c.policy())["min_height"] == 0
        feed(vm, *fixture())
        assert json.loads(c.anchor())["decision"]["admitted"] is True


def test_no_deploy_args_use_default_policy():
    vm = VMContext()
    vm.check_pickling = True
    owner = create_address("btc-noargs-owner")
    with vm.activate(), vm.prank(owner):
        c = deploy_contract(SRC, vm)
        feed(vm, *fixture())
        assert json.loads(c.anchor())["decision"]["admitted"] is True


def test_deployment_policy_is_immutable(node):
    vm, c = node
    policy = json.loads(c.policy())
    assert policy["min_height"] == 0
    assert policy["owner"].lower() == "0x" + bytes(OWNER).hex()
