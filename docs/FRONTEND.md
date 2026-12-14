# Splitting the frontend — the UI only submits Intelligent Contracts

The reference project has no UI at all. Verdict Loom splits it: every decision lives in
`contracts/VerdictLoom.py`, and the browser is only a carrier.

## Rules

1. **No business logic in the browser.** No medians, no ranking, no margin checks on the
   client. The client builds calldata with exactly the arguments of a public method.
2. **Never trust state before the transaction id and the execution result.**
   `ACCEPTED` / `FINALIZED` does not prove the contract returned successfully — always
   check `isSuccessful(receipt)`.
3. **Separate failures before and after the tx id.** Wallet rejection, low balance or
   invalid input means no tx id exists: fix it and submit again. A failure *after* a tx
   id exists must never be blindly resubmitted — read the case state first.
4. **Two clients.** A read client with no wallet (`readContract` is free) and a write
   client signing through an EIP-1193 provider, both bound to the same chain object.
5. **Fees.** Estimate on the exact payload with
   `estimateTransactionFeesForWrite`, then `writeContract` with
   `fees.distribution` + `fees.feeValue`. Production apps should use a checked-in
   `fee-profile.json` instead of simulating on every click.

## Flow

```text
[form: pick a case / option]
        |  buildCall(fn, args)          <- payload only
        v
[estimateTransactionFeesForWrite]       <- fee quote for that payload
        |
        v
[writeContract]  ------------------->  GenLayer RPC  --->  consensus
        |                                    |
        |  txId                             | leader + validators
        v                                    v
[waitForDecision -> waitForFinalization] ---> execution result
        |
        v
[isSuccessful?] -- yes --> [readContract get_case / verdict] --> render
```

## Public methods the UI may call

| Method | Kind | When the UI calls it |
|---|---|---|
| `open_case` | write | the user creates a case |
| `assess` | write | the owner presses "score" (runs the three ballots) |
| `activate` | write | the owner presses "mint certificate" while `CERTIFIED` |
| `cancel` | write | the owner cancels before activation |
| `verdict` | view | render the result — no fee, `model_calls: 0` |
| `get_case` | view | render status, `case_hash`, `receipt_hash`, `certificate_hash` |
| `get_attempt` | view | inspect the receipt of attempt *n* |

Nothing else. The UI never calls a model, never talks to an RPC other than GenLayer, and
never decides a result itself.

## Code

`../samples/submit.ts` is the single submission layer
(`buildCall` → `quote` → `submit` → `settle` → `readCase`). The code shown on the site is
loaded from that file with `?raw`, so the displayed code **is** the shipped code.

## Reference implementation in this repository

`../frontend/` is a documentation site plus an interactive payload builder. The console
in it is a **simulation** — it shows the exact payload and the exact call sequence, but
it opens no RPC and signs nothing. The real submission code is `samples/submit.ts`.
