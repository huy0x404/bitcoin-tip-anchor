# Bitcoin Tip Anchor

A standalone GenLayer Intelligent Contract that anchors a Bitcoin chain tip only when **two independently operated indexers agree on the exact block height and hash**, subject to an owner-set minimum height. It provides an objective, consensus-verified checkpoint for cross-chain proofs and timestamp anchoring.

## Why this exists

A checkpoint anchored from one block explorer is only as trustworthy as that explorer's view of the chain. This contract asks Blockchain.info and Mempool.space for the same tip, discards indexer-specific payload (for example Blockchain.info's large `txIndexes` array and block `time`), and requires exact height-and-hash agreement before publishing an anchor. If the two indexers disagree — during a reorg or an indexer lag — the contract records `tip_mismatch` without activating anything.

## GenLayer consensus

At deployment the owner sets an optional minimum height floor. `anchor()` queries three bounded public endpoints: Blockchain.info's `latestblock` JSON, Mempool.space's tip hash and tip height. All responses are capped at 256 KB; JSON is parsed with duplicate-key rejection, `block_index` must agree with `height`, and hashes must match `[0-9a-f]{64}`.

The canonical verdict keeps only the height and hash from each indexer, the floor, agreement, admission and reason. Validators independently re-query all three endpoints and recompute the verdict. Equivalence is deliberately **strict** on height, hash, flags, reason and floor: a tip advance between leader and validators is a rollback rather than a forged anchor. Indexer-only fields (`txIndexes`, `time`, key order, extra fields, whitespace) are ignored. Availability or malformation failures revert atomically with no receipt.

## State and calls

| Call | Result |
| --- | --- |
| `policy()` | Immutable owner and minimum height floor |
| `anchor()` | Owner-only; records a complete two-indexer verdict |
| `current()` | Latest admitted receipt, or empty string |
| `anchor_record(number)` | An exact historic receipt, or empty string |

Agreement is separate from activation: `tip_mismatch` and `below_min_height` are auditable receipts that never replace the active anchor.

## Verdict shape

```json
{
  "min_height": 0,
  "blockchain": {"height": 981181, "hash": "000000000000000000010bd7de42cefa58699c821de6ba50c09624213e56991f"},
  "mempool": {"height": 981181, "hash": "000000000000000000010bd7de42cefa58699c821de6ba50c09624213e56991f"},
  "agreed": true,
  "admitted": true,
  "reason": ""
}
```

## Scope and bounds

This is a two-indexer tip agreement primitive, **not** a Bitcoin light client, a PoW verifier, or a finality guarantee. It trusts two public API operators and does not verify block headers or chain work. Only the three fixed endpoints, 256 KB responses, 64 lowercase hex hashes and heights up to 99,999,999 are supported; the height floor is capped at 10,000,000. A block found during a consensus round causes a safe rollback.

Empty or omitted constructor arguments select floor `0`, so a bare Studio deploy works. Explicit values are strictly validated.

## Reproduce (no wallet required)

```
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:GENVM_VERSION="v0.6.0-rc19"; .\.venv\Scripts\python.exe -m pytest -q
$env:GENVM_VERSION="v0.6.0-rc19"; .\.venv\Scripts\python.exe scripts/replay_tip.py
```

On macOS/Linux use `python3.12 -m venv .venv`, `source .venv/bin/activate` and normal shell exports.

The replay fetches the live tip from all three endpoints, admits it under floor `0`, then shows a floor above the current height recording `below_min_height` with validators agreeing on both. Output goes to `evidence/replay_output.json`.

## Layout

- `contracts/bitcoin_tip_anchor.py` — the Intelligent Contract
- `tests/test_gate.py` — Direct Mode suite (27 tests)
- `scripts/replay_tip.py` — live two-indexer replay with no wallet
- `evidence/` — local verification and replay output
- `verification.json` — machine-readable verification record
- `DEPLOY.md` — Studio constructor arguments

[Blockchain.info API](https://blockchain.info/api) · [Mempool.space API](https://mempool.space/docs/api/rest) · [GenLayer Direct Mode](https://docs.genlayer.com/api-references/genlayer-test/direct)
