# Verdict Loom

A **GenLayer Intelligent Contract** that turns a short, subjective question into a
canonical ranking certificate — deterministically.

> Repository layout: this folder (`verdict-loom/`) is the whole Intelligent Contracts
> project — contract, tests, samples, docs and the deployment record. The web UI lives
> in `../frontend/` and only ever *sends* calls; it contains no business logic.

## Deployment

| Field | Value |
|---|---|
| Network | Studionet, chain ID **61999** |
| RPC | `https://studio.genlayer.com/api` |
| Explorer | `https://explorer-studio.genlayer.com` |
| Contract | **`0xb522EaADb05f973ff77B87f0bB8dF1d687b0137C`** |
| Source SHA-256 | `22d520780b50e7f5b937c67c94f1d43ad8b304c5b84fe7f27ac7128baa65a971` |

Full record, lifecycle placeholders and the verification checklist:
[`deployments/DEPLOYMENT.md`](deployments/DEPLOYMENT.md).

## What the contract does

1. `open_case(purpose, question, options_json)` locks the owner, the question and 2–6
   named options, and returns a case id.
2. `assess(case_id, case_hash)` runs **three independent ballots** through
   `gl.nondet.exec_prompt`. Deterministic code then computes the **median** score per
   option, ranks by `(median desc, option order)`, and requires
   `margin >= 2` **and** `quorum >= 2`.
   - enough agreement → `CERTIFIED`
   - too close or a split panel → `CONTESTED`
   - malformed / open-world model output → `UNRESOLVED`
3. `activate(case_id, receipt_hash)` mints the certificate exactly once → `ACTIVE`.
4. `verdict(case_id, certificate_hash, option_key)` reads the certificate back and
   returns `model_calls: 0`. No model call ever happens on the read path.

Every decline is normalized into a structured shape, so an unsure reading can never
masquerade as an agreed result. Canonical JSON + SHA-256 bind the case, the prompt, each
ballot, the receipt and the certificate.

## Layout

```text
verdict-loom/
├── contracts/VerdictLoom.py     the Intelligent Contract (GenVM / py-genlayer)
├── tests/test_verdict_loom.py   10 unittest cases, genlayer stubbed, no network
├── samples/cases.json           payloads + controlled model output + expected results
├── samples/submit.ts            the only submission layer a UI needs (genlayer-js)
├── deployments/DEPLOYMENT.md    network, address, source hash, lifecycle record
├── deployments/studionet.json   machine-readable deployment record
├── docs/COMPARISON.md           architecture / features / contract-content comparison
├── docs/FRONTEND.md             how the UI is split off and what it may call
├── docs/TESTING.md              local test guide + on-chain test guide
└── README.md                    this file
```

## Quick start

```bash
# 1) local tests — no GenVM, no network, no fees
python3 tests/test_verdict_loom.py -v
# Ran 10 tests in 0.02s / OK

# 2) deploy (from the repository root)
npx genlayer deploy verdict-loom/contracts/VerdictLoom.py

# 3) open a case — payload from samples/cases.json
#    write open_case('Release board', '<question>', '<options_json>')

# 4) assess — case_hash comes from get_case(0)
#    expected: decision CERTIFIED, medians [8, 4], margin 4, quorum 3

# 5) activate — receipt_hash comes from get_case(0)  ->  status ACTIVE

# 6) read the verdict — no fee, no model call
#    view verdict(0, certificate_hash, 'alpha')  ->  selected true, model_calls 0
```

See [`docs/TESTING.md`](docs/TESTING.md) for the full guide.

## What this project does not claim

- Local tests drive the model output; they do not run native GenVM and do not measure
  model quality.
- The contract supplies a *scoring* result for the supplied question and options only.
  It does not authenticate real-world facts about the options.
- No legal, medical, employment, credit or other high-impact decision is supported.
- No funds are held, transferred or locked. Users pay their own transaction fees.

## Documentation

| File | Contents |
|---|---|
| [`docs/COMPARISON.md`](docs/COMPARISON.md) | architecture, features and contract content compared with the reference project |
| [`docs/FRONTEND.md`](docs/FRONTEND.md) | the split: what the UI is allowed to call |
| [`docs/TESTING.md`](docs/TESTING.md) | 10 local tests + the on-chain test procedure |
| [`deployments/DEPLOYMENT.md`](deployments/DEPLOYMENT.md) | Studionet deployment record |
