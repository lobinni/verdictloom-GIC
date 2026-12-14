# Testing guide

Two layers: **offline tests** that run anywhere in seconds, and an **on-chain test**
that exercises the deployed contract on Studionet.

---

## 1. Offline tests

```bash
# from the repository root
python3 verdict-loom/tests/test_verdict_loom.py -v
```

Recorded result:

```text
Ran 10 tests in 0.028s

OK
```

No GenVM, no network, no wallet, no fees. Python 3.9+ is enough; there are no
third-party dependencies.

### How the harness works

`tests/test_verdict_loom.py` installs a stub for `genlayer`, `genlayer.types`,
`gl.public`, `gl.storage.TreeMap`, `gl.message.sender_address`,
`gl.nondet.exec_prompt` and `gl.vm.run_nondet_default`, then imports
`contracts/VerdictLoom.py` with `importlib` **while the stub is still in
`sys.modules`**.

| Hook | Purpose |
|---|---|
| `runtime.output` | model result returned to the leader |
| `runtime.second` | model result returned to the validator (used for disagreement tests) |
| `runtime.mutate` | corrupts the leader result to prove receipt binding |
| `runtime.prompts` | records every prompt for byte-budget assertions |

So the tests exercise the **real contract source** — parsing, hashing, aggregation,
state transitions, guards — with fully controlled model output. They do not run native
GenVM and do not measure model quality.

### The 10 cases

| # | Test | What it proves |
|---|---|---|
| 01 | `test_certification_activation_and_deterministic_lookup` | CERTIFIED → ACTIVE → `verdict()` lookups are correct; exactly 2 prompts per `assess` |
| 02 | `test_aggregate_matches_independent_reference` | medians and ranking match an independent reference; exact ties fall back to option order |
| 03 | `test_contested_by_margin_is_retried_then_final` | margin 1 < 2 → CONTESTED → RETRYABLE → CONTESTED_FINAL |
| 04 | `test_split_opposition_fails_quorum` | quorum 1 < 2 → CONTESTED even though the margin is 5 |
| 05 | `test_uncertain_and_malformed_ballots_never_activate` | CONTEXT_GAP and an out-of-range score → UNRESOLVED_FINAL; `activate` always raises |
| 06 | `test_owner_and_hash_guards` | wrong owner, wrong `case_hash`, wrong `receipt_hash` → `UserError` |
| 07 | `test_activation_once_cancel_and_certificate_binding` | activation happens exactly once; cancellation blocks everything afterwards |
| 08 | `test_receipt_binding_and_semantic_disagreement` | a receipt that differs by one byte → `AssertionError`, `attempts` stays 0 |
| 09 | `test_complete_prompt_and_input_guards` | `inspected_bytes`, `truncated=false`, single option / duplicate key / blank question rejected |
| 10 | `test_verdict_requires_active_certificate` | `verdict` before ACTIVE raises; `get_attempt(0, 5)` raises |

### Running a single test

```bash
python3 -m unittest verdict-loom.tests.test_verdict_loom.VerdictLoomTests.test_receipt_binding_and_semantic_disagreement -v
# or, without package layout:
python3 verdict-loom/tests/test_verdict_loom.py VerdictLoomTests.test_receipt_binding_and_semantic_disagreement -v
```

### What a red test usually means

| Symptom | Cause |
|---|---|
| `Receipt disagreement` (AssertionError) | the validator recomputed a different receipt — a receipt field is no longer bound, or a model branch is not deterministic |
| `UserError: Owner and exact case hash required` | the test forgot to read `case_hash` from `get_case()` |
| `No such attempt` | `MAX_ATTEMPTS` or the attempt key format changed |
| import error on `genlayer` | the stub is installed after the contract import — import the contract inside the `try/finally` |

---

## 2. On-chain test (Studionet)

Prerequisites: Studio account with faucet GEN, the deployed address
`0xb522EaADb05f973ff77B87f0bB8dF1d687b0137C`, chain ID **61999**.

### Step 1 — source parity

```bash
sha256sum verdict-loom/contracts/VerdictLoom.py
# 22d520780b50e7f5b937c67c94f1d43ad8b304c5b84fe7f27ac7128baa65a971
```

The explorer must show this source for the deployed address.

### Step 2 — open a case

Payload from `samples/cases.json` → `open_case.args`:

```json
[
  "Release board",
  "Which option should the release board pick?",
  "[{\"key\":\"alpha\",\"label\":\"Ship the release candidate\"},{\"key\":\"beta\",\"label\":\"Hold the release candidate\"}]"
]
```

Expected: `0`, then `get_case(0).status == "OPEN"` with two locked options.

### Step 3 — assess

Read `get_case(0)` and pass its exact `case_hash` to `assess(0, case_hash)`.

Expected receipt:

| Field | Expected |
|---|---|
| `decision` | `CERTIFIED` |
| `aggregate.medians` | `[8, 4]` |
| `aggregate.ranking` | `[0, 1]` |
| `aggregate.margin` | `4` |
| `aggregate.quorum` | `3` |
| `status` | `CERTIFIED` |
| `truncated` | `false` |

### Step 4 — activate

Read `receipt_hash` from `get_case(0)`, call `activate(0, receipt_hash)`.

Expected: a `certificate_hash`, `status == "ACTIVE"`, `certificate.winner == "alpha"`.

### Step 5 — read the verdict

```text
verdict(0, certificate_hash, "alpha")
  -> selected true, rank 0, median 8, margin 4, quorum 3, model_calls 0
verdict(0, certificate_hash, "beta")
  -> selected false, rank 1, median 4
```

Read-only: no fee, no signature, no model call.

### Step 6 — record the evidence

Copy each finalized transaction hash into
[`deployments/DEPLOYMENT.md`](../deployments/DEPLOYMENT.md) and
[`deployments/studionet.json`](../deployments/studionet.json). Record **finalized and
successful** receipts only: `ACCEPTED`/`FINALIZED` does not prove the contract returned
successfully — check the execution result is `FINISHED_WITH_RETURN`.

### Negative paths worth exercising on-chain

| Case | How | Expected |
|---|---|---|
| contested by margin | two options with near-equal scores | `CONTESTED`, `activate` raises |
| contested by quorum | a panel split across different winners | `CONTESTED` despite a large margin |
| open world | model answers `CONTEXT_GAP` | `UNRESOLVED`, never certified |
| wrong caller | a second account calls `assess` | `UserError` |
| replay | call `activate` twice | second call raises |

---

## 3. Scope

- Offline tests are controlled-output tests; they are not a benchmark of model quality.
- On-chain tests cost Studio test fees only; the contract never holds or moves GEN.
- Preserve real failures. A transaction that finalized but did not execute successfully
  is a failed test, not a passing one.
