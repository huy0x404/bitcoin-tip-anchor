"""Replay live Bitcoin chain-tip data from two indexers through Direct Mode."""
from pathlib import Path
import json
import re
import requests
from gltest.direct import VMContext, create_address, deploy_contract

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts" / "bitcoin_tip_anchor.py"
BC = "https://blockchain.info/latestblock"
HASH_URL = "https://mempool.space/api/blocks/tip/hash"
HEIGHT_URL = "https://mempool.space/api/blocks/tip/height"


def get(url):
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    return response.content


bc_body = json.loads(get(BC))
hash_body = get(HASH_URL)
height_body = get(HEIGHT_URL)
height = int(height_body.decode().strip())
print("live tip:", height, hash_body.decode().strip())


def run(min_height, seed):
    vm = VMContext()
    vm.check_pickling = True
    with vm.activate(), vm.prank(create_address(seed)):
        c = deploy_contract(CONTRACT, vm, min_height)
        vm.clear_mocks()
        vm.mock_web("^" + re.escape(BC) + "$", {"status": 200, "body": json.dumps(bc_body)})
        vm.mock_web("^" + re.escape(HASH_URL) + "$", {"status": 200, "body": hash_body})
        vm.mock_web("^" + re.escape(HEIGHT_URL) + "$", {"status": 200, "body": height_body})
        receipt = c.anchor()
        assert vm.run_validator() is True
        return json.loads(receipt)


first = run(0, "tip-replay-owner")
assert first["decision"]["admitted"] is True and first["decision"]["agreed"] is True

second = run(height + 10_000, "tip-replay-floor")
assert second["decision"]["agreed"] is True
assert second["decision"]["admitted"] is False
assert second["decision"]["reason"] == "below_min_height"

receipts = [first, second]
out = ROOT / "evidence" / "replay_output.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(receipts, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipts, indent=2))
