# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
"""Two-indexer Bitcoin chain-tip anchor with strict canonical equivalence."""
import json
import re
import genlayer as gl
from genlayer import Address, u256
from genlayer.storage import TreeMap

MAX_BODY = 262_144
HASH = r"[0-9a-f]{64}"
HEIGHT = r"(?:0|[1-9][0-9]{0,8})"
FIELDS = ["min_height", "blockchain", "mempool", "agreed", "admitted", "reason"]
SOURCE_FIELDS = ["height", "hash"]
DEFAULT_MIN_HEIGHT = 0
MAX_MIN_HEIGHT = 10_000_000


def dump(v) -> str:
    return json.dumps(v, sort_keys=True, separators=(",", ":"))


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key")
        result[k] = v
    return result


def read(url: str) -> bytes:
    result = gl.nondet.web.get(url)
    data = result.body
    if result.status != 200 or not isinstance(data, bytes) or len(data) > MAX_BODY:
        raise ValueError("Indexer unavailable, non-200, or oversized")
    return data


def parse_hash(value) -> str:
    if not isinstance(value, str) or not re.fullmatch(HASH, value):
        raise ValueError("Malformed block hash")
    return value


def parse_height(value) -> int:
    if type(value) is int:
        text = str(value)
    elif type(value) is str:
        text = value
    else:
        raise ValueError("Malformed block height")
    if not re.fullmatch(HEIGHT, text) or int(text) > 99_999_999:
        raise ValueError("Malformed block height")
    return int(text)


def blockchain_tip() -> dict:
    doc = json.loads(read("https://blockchain.info/latestblock"), object_pairs_hook=unique)
    if not isinstance(doc, dict):
        raise ValueError("Invalid blockchain.info record")
    height = parse_height(doc.get("height"))
    if parse_height(doc.get("block_index")) != height:
        raise ValueError("Inconsistent blockchain.info height fields")
    return {"height": height, "hash": parse_hash(doc.get("hash"))}


def mempool_tip() -> dict:
    raw = read("https://mempool.space/api/blocks/tip/hash")
    hash_text = raw.decode("utf-8").strip()
    height_text = read("https://mempool.space/api/blocks/tip/height").decode("utf-8").strip()
    return {"height": parse_height(height_text), "hash": parse_hash(hash_text)}


def observe(min_height: int) -> str:
    a, b = blockchain_tip(), mempool_tip()
    agreed = a["height"] == b["height"] and a["hash"] == b["hash"]
    if not agreed:
        reason = "tip_mismatch"
    elif a["height"] < min_height:
        reason = "below_min_height"
    else:
        reason = ""
    return dump({
        "min_height": min_height,
        "blockchain": a,
        "mempool": b,
        "agreed": agreed,
        "admitted": agreed and reason == "",
        "reason": reason,
    })


def equivalent(expected: str, proposed: str) -> bool:
    # Chain tips are objective and change only on a new block or reorg. Any
    # tip change between leader and validators is a rollback rather than a
    # forged anchor. Indexer-only noise (txIndexes, time, key order, extra
    # fields) is not part of the canonical verdict.
    try:
        own, prop = json.loads(expected), json.loads(proposed)
    except Exception:
        return False
    if not isinstance(own, dict) or not isinstance(prop, dict):
        return False
    if sorted(own.keys()) != sorted(FIELDS) or sorted(prop.keys()) != sorted(FIELDS):
        return False
    for key in FIELDS:
        if key == "blockchain" or key == "mempool":
            continue
        if own[key] != prop[key]:
            return False
    for name in ("blockchain", "mempool"):
        x, y = own[name], prop[name]
        if not isinstance(x, dict) or not isinstance(y, dict):
            return False
        if sorted(x.keys()) != sorted(SOURCE_FIELDS) or sorted(y.keys()) != sorted(x.keys()):
            return False
        if type(y["height"]) is not int or type(y["hash"]) is not str:
            return False
        if x["height"] != y["height"] or x["hash"] != y["hash"]:
            return False
    return True


class BitcoinTipAnchor(gl.contract.Contract):
    owner: Address
    min_height: u256
    active_receipt: str
    attempts: u256
    anchors: TreeMap[u256, str]

    def __init__(self, min_height: u256 = DEFAULT_MIN_HEIGHT):
        height = DEFAULT_MIN_HEIGHT if min_height == "" or int(min_height) == 0 else int(min_height)
        if not 0 <= height <= MAX_MIN_HEIGHT:
            raise ValueError("Minimum height out of policy bounds")
        self.owner = gl.message.sender_address
        self.min_height = u256(height)
        self.active_receipt = ""
        self.attempts = u256(0)

    @gl.public.view
    def policy(self) -> str:
        return dump({"min_height": int(self.min_height), "owner": str(self.owner)})

    @gl.public.view
    def current(self) -> str:
        return self.active_receipt

    @gl.public.view
    def anchor_record(self, number: u256) -> str:
        return self.anchors.get(number, "")

    @gl.public.write
    def anchor(self) -> str:
        if gl.message.sender_address != self.owner:
            raise ValueError("Only the owner may anchor a chain tip")
        floor = int(self.min_height)

        def observe_fn():
            return observe(floor)

        def validate(proposed: gl.vm.Result) -> bool:
            if not isinstance(proposed, gl.vm.Return) or type(proposed.calldata) is not str:
                return False
            try:
                return equivalent(observe_fn(), proposed.calldata)
            except Exception:
                return False

        result = json.loads(gl.vm.run_nondet(observe_fn, validate))
        number = u256(int(self.attempts) + 1)
        receipt = dump({"number": int(number), "decision": result})
        self.anchors[number] = receipt
        self.attempts = number
        if result["admitted"]:
            self.active_receipt = receipt
        return receipt
