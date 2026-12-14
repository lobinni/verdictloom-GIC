# Deployment record — Verdict Loom

## Network

| Setting | Value |
|---|---|
| Network alias | `studionet` |
| Chain ID | **61999** (0xF22F) |
| GenLayer RPC | `https://studio.genlayer.com/api` |
| Explorer | `https://explorer-studio.genlayer.com` |
| Currency | GEN (testnet) |
| Faucet | built into Studio (💧 in the account selector) |

Do not confuse this with the Studio development preview, chain ID **61997**
(`explorer-studio-dev.genlayer.com`). The two environments have different chain IDs and
different deployments.

## Deployed contract

| Field | Value |
|---|---|
| Name | `VerdictLoom` |
| Address | **`0xb522EaADb05f973ff77B87f0bB8dF1d687b0137C`** |
| Explorer | <https://explorer-studio.genlayer.com/address/0xb522EaADb05f973ff77B87f0bB8dF1d687b0137C> |
| Schema | `verdict-loom-v1` |
| Source | `contracts/VerdictLoom.py` |
| Source size | 12 130 bytes |
| Source SHA-256 | `22d520780b50e7f5b937c67c94f1d43ad8b304c5b84fe7f27ac7128baa65a971` |
| Constructor args | none |
| Value sent | 0 GEN |
| Machine-readable copy | [`studionet.json`](studionet.json) |

Recompute the fingerprint before you trust anything else:

```bash
sha256sum verdict-loom/contracts/VerdictLoom.py
```

The deployed source must match this file byte for byte. A explorer address with a
different source hash is a different contract.

## Lifecycle transactions

The four writes that make up one successful run. **Transaction hashes are deliberately
left as `RECORD_TX_HASH` placeholders** — this file records receipts that were actually
observed, never invented ones. Fill them in from the explorer after each step finalizes.

| # | Method | Args | Tx hash | Observed result |
|---|---|---|---|---|
| 1 | *(deploy)* | `[]`, 0 GEN | `RECORD_TX_HASH` | `RECORD_STATUS` |
| 2 | `open_case` | `purpose, question, options_json` | `RECORD_TX_HASH` | `RECORD_STATUS` |
| 3 | `assess` | `case_id, case_hash` | `RECORD_TX_HASH` | `RECORD_STATUS` |
| 4 | `activate` | `case_id, receipt_hash` | `RECORD_TX_HASH` | `RECORD_STATUS` |

Read-only follow-ups (no transaction, no fee):

```text
get_case(0)            -> status, case_hash, receipt_hash, certificate_hash
verdict(0, cert, key)  -> selected, rank, median, margin, quorum, model_calls = 0
```

## Verification checklist

1. `sha256sum contracts/VerdictLoom.py` matches the value above.
2. The explorer shows the same address and chain (61999).
3. Each recorded transaction is **finalized** *and* executed with
   `FINISHED_WITH_RETURN`. Finalized alone is not success — an accepted transaction that
   reverted leaves state unchanged.
4. `get_case(0)` after `assess` reports `CERTIFIED` with the expected `medians`,
   `margin` and `quorum`.
5. `verdict(...)` returns `model_calls: 0`.

## What this record does and does not claim

- It claims a deployed, callable `VerdictLoom` on Studionet at the address above.
- It does **not** claim that the full `open_case → assess → activate` path has been
  recorded on-chain until the table above is filled with real finalized hashes.
- Local tests (`tests/test_verdict_loom.py`) are controlled-output tests. They do not run
  native GenVM and do not measure model quality.
- No funds are held, transferred or locked by this contract. Users pay their own
  transaction fees.
