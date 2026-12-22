# Local verification — Bitcoin Tip Anchor

Date: 22 December 2026. No wallet was used; all checks ran locally in GenLayer Direct Mode.

## Environment

- Python 3.12.10, `genlayer-test==0.30.2`, `genlayer-py==0.19.2`, `cloudpickle==3.1.3`
- `GENVM_VERSION=v0.6.0-rc19`
- Contract source SHA-256: `13c331d71ecf1efa9024efabdb49c90cea4c0c0096ac3c16289f7acdb58878cc`

## Tests

`python -m pytest -q` → **27 passed, 0 failed**.

Coverage includes:

- admission when both indexers agree on height and hash, with active receipt and validator agreement;
- auditable negative verdicts `tip_mismatch` (hash or height) and `below_min_height`;
- strict equivalence: ignores `txIndexes`, block time, key order, extra fields and whitespace; rejects any height, hash, flag, reason or floor change and any live tip advance;
- upstream failures that revert atomically: non-200 on each endpoint, invalid JSON, duplicate JSON keys, malformed hash or height, inconsistent `block_index`, oversized bodies;
- owner-only anchoring and monotone numbered receipts;
- bare, empty and omitted constructor arguments resolving to floor `0`;
- immutable deployment policy.

The contract was loaded and executed by GenVM v0.6.0-rc19 during every test; no AST-level restriction was encountered.

## Live replay

`python scripts/replay_tip.py` fetched the live tip from Blockchain.info and Mempool.space over HTTPS and replayed them through the same contract and captured validators. Both validators agreed on both runs. Observed tip: height **981181**, hash `000000000000000000010bd7de42cefa58699c821de6ba50c09624213e56991f`.

1. Floor `0`: `agreed: true`, `admitted: true`, active anchor published.
2. Floor `991181`: `agreed: true`, `admitted: false`, `reason: "below_min_height"`, no active anchor.

Full output: `evidence/replay_output.json`; machine-readable summary: `verification.json`.

## Studio Dev status

This build has **not** been deployed to Studio Dev because no wallet was available during verification. On-chain transaction hashes should be appended here after deployment under Full Consensus. Constructor arguments are in `DEPLOY.md`.
