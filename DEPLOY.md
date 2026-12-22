# Studio deployment — constructor arguments

`__init__(min_height: u256)`

| Position | Field | Example | Rule |
| --- | --- | --- | --- |
| 0 | `min_height` | `800000` | integer 0–10,000,000 (0 = no floor) |

Empty or zero arguments select floor `0`, so a bare Studio deploy works.

Explicit deployment input:

```json
{"args":[800000]}
```

If the dialog asks for raw calldata, paste:

```
DgRhcmdzDYHQhgM=
```

Keep `fee_value`, `salt_nonce`, `user_value` and `valid_until` as they are. After finalization check **GenVM Result: SUCCESS** — `FINALIZED` plus `Accepted` can still mean the validators agreed on an execution error.

## After deployment

1. Call `policy()` and confirm `min_height` and the owner address.
2. Call `anchor()` from the owner wallet. Expect `admitted: true`, `agreed: true`, with identical height and hash from both indexers.
3. Deploy a second instance with a floor well above the current Bitcoin height (for example `{"args":[991181]}`) and call `anchor()` — expect `agreed: true`, `admitted: false`, `reason: "below_min_height"`.
4. Send the deployment and anchor hashes back to record on-chain evidence.
