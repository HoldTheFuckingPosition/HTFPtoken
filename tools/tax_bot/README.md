# HTFP V2 tax operator

Python 3.12 with solders 0.29.0. Run from the repository root.
The default command performs a **read-only Devnet scan** and emits one
plan as JSON lines. No public execution mode, signer, reward or service
exists. The operator checks the bound Devnet pool and the active 8%
native transfer fee. Amounts are raw HTFP units or SOL/wSOL lamports.

## Plan directly from Solana RPC

```sh
python3 -B -m tools.tax_bot
python3 -B -m tools.tax_bot --batch 12 --min-credit 20000
```

The client checks the Devnet genesis, discovers sources with
`getProgramAccounts` and reads the current Volume sequence with
`getAccountInfo`. One finalized `getMultipleAccounts` call supplies the
bank used to authenticate the HTFP executable and dependencies, recompute
the temporary PDA, validate custody and price the sale. Neither the Raydium
API nor a founder wallet, fee collection account or Locker is required.

Discovery uses Token-2022 mint and account-type filters. A [current finalized
read](../devnet_readback/README.md) re-reads the bound accounts, including
the pool vault, and up to 45 further candidates in one bank. Repeat
`--source ADDRESS` to reserve a place in that read. A failed index query
reports incomplete coverage. Truncation and excluded accounts are reported
separately. Amounts reflect only the available snapshot. Additional fees may
arrive while scanning.

Recover includes positive withholding, the mint and custody withholding.
Ordinary balances, unbooked custody deposits and booked inventory stay separate.
One cycle considers up to one Recover followed by one atomic Process + Finalize.
Source priority follows withholding, then address. The 32-source protocol
limit also obeys actual serialized message size and account limits. Here
24 sources fit in a 1232-byte legacy packet. Remaining sources can be picked
up on the next cycle. Each settlement re-reads booked inventory and effective
reserves. The largest admitted multiple of eight is
`8 × min(floor(booked / 8), floor(floor(X / 100) / 5))`, where X excludes
the three HTFP fee liabilities. Gross sale is 5/8 before withholding.
The remaining 3/8 burns. A prior estimate cannot guarantee an execution price.

For an established pool, `market.rates` reports current trade, creator,
protocol and fund rates in ppm. BothToken charges the input after native
withholding. Round the combined fee up once, allocate the creator portion
proportionally rounded down, then allocate protocol and fund from the
remaining trade fee. Both effective reserves exclude all three liabilities
on their respective sides. A higher external rate can leave a tiny positive
SOL credit. D48 limits gross quantity only. No extra HTFP rate cap applies.
The reviewed CPMM refuses two zero fee components. The planner defers that
case and paused swaps before spending on Recover.

An independent operator can use the [instruction builders](planner.py)
with a separately authorized payer. If the plan selects recovery, simulate
and submit `recover(batch)` with a fresh blockhash, confirm it and read
the finalized bank again. Replan from confirmed inventory with
`booked_only=True`. The two instructions from `process(payer, sequence,
quantity)` must share one transaction with Finalize last. Simulate the
exact message, check fees and the rent advance, and reconcile the
[finalized events and balances](../../docs/HTFP-V2-INTERFACE.md) before
another attempt. The on-chain quote uses the execution bank. A changed
rate can change proceeds even after simulation.

Default policy defers nonpositive output or expected vault credit below
estimated network fees. When inventory alone is sufficient, adding Recover
must justify its extra fee or satisfy a higher requested minimum. The
`--allow-subsidy` policy permits positive credit below fee cost. The estimate
assumes one 5000-lamport fee per packet and zero priority fees, consistent
with the local fixture. No expense is paid back by the protocol. Only the
actual temporary wSOL rent advance is refundable. The estimate separates
that cash requirement from expense and excludes it from vault credit.
These choices impose no on-chain threshold, quota or pacing rule.

## Bounded isolated execution

Use the [Agave 4.2 runner](../../tests/v2/svm/README.md) and its build
instructions to set `runner`. Keep captures and checkpoints outside Git.
The example obtains one fresh read-only capture. Later commands use only
the supplied accounts and the local SVM. No live bot process is started.

```sh
out=$(mktemp -d)
python3 -B -m tools.devnet_readback.current --capture "$out/bank.json"
python3 -B -m tools.tax_bot --snapshot "$out/bank.json"
python3 -B -m tools.tax_bot --snapshot "$out/bank.json" --local \
  --runner "$runner" --state "$out/state.json" --cycles 2 --allow-subsidy
python3 -B -m tools.tax_bot --snapshot "$out/bank.json" --local \
  --runner "$runner" --state "$out/state.json"
```

The runner accepts only unsigned packets. It models a disposable System
payer (`--funding` on first creation, default 10000000 lamports). Each local
transaction checkpoints the copied bank and progress together. A single
writer lock protects the file. Reuse the same input and state to resume.
The operator checks inventory and sequence after an interruption and
regenerates the next plan. Restarting after Recover avoids harvesting the
same cleared source twice. The bank is independent of later public changes.
Absent future temporary PDAs are modeled as empty. A new capture requires
a separate state file. Each invocation allows 1–10 cycles and stops on
deferral or mismatch.

## Checks

```sh
python3 -B -m unittest discover -s tests/tax_bot -v
python3 -B tests/tax_bot/scenarios.py --snapshot "$out/bank.json" --runner "$runner"
```

The offline unit tests include the historical 280-lamport quote versus
10000 in operator fees. The integration scenario uses the actual reviewed
V2 and token/CPMM images with synthetic holder balances split from the
participant-one fixture and disposable test identities. It runs two
profitable cycles after simulated taxed activity, including Recover restart,
a pool outage, a competing caller, stale quote refusal, and the previous
sale's tax. An equal-total reallocation exercises stale quotes, a swap
pause, repricing and rejection of incorrect liabilities. A separate fork
exercises a synthetic 3510-lamport System payment, an excessive-minimum
refusal and holder redemption with no bot and no pool. Disposable test
signatures are verified in memory and removed before local execution.
This scenario requires a sufficiently funded participant-one fixture.
