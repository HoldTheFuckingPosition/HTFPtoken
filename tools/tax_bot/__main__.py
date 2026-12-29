"""One read-only Devnet tax plan by default. Local execution needs an explicit snapshot."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from urllib.error import URLError

from tools.devnet_readback import check, current
from .local import Bank, disposable, initialize
from .planner import (PK, R, Policy, discover, inventory, plan, require, temporary)


def live(sources):
    """Use a mint index only for candidate discovery. Quote from one subsequent bank."""
    require(check.rpc('getGenesisHash', []) == check.GENESIS, 'expected Devnet')
    explicit = {str(PK(k)) for k in sources}
    require(len(explicit) <= 45, 'at most 45 explicit source addresses')
    slot, extra = current.MIN_SLOT, set()
    scan = dict(scope='known roles and explicit sources')
    filters = [{'memcmp': {'offset': 0, 'bytes': R['MINT']}},
               {'memcmp': {'offset': 165, 'bytes': '3'}}]  # base58 of token type byte 02
    try:
        index = check.rpc('getProgramAccounts', [R['TOKEN2022'], dict(
            check.FINAL, encoding='base64', filters=filters, withContext=True, minContextSlot=slot)])
    except (ValueError, URLError, TimeoutError):
        scan['warning'] = 'RPC mint index unavailable. Only named and bound accounts are covered.'
    else:
        slot = index['context']['slot']
        positive, skipped = discover({a['pubkey']: a['account'] for a in index['value']})
        unknown = set(positive) - set(R.values()) - explicit
        extra = set(sorted(unknown, key=lambda a: (-positive[a], a))[:45-len(explicit)])
        scan.update(scope='mint index and bound roles', discovery_slot=slot,
                    truncated=len(unknown)-len(extra), excluded=skipped)
    return current.capture(slot, explicit | extra, for_tax=True), scan


def store(path, payload):
    """Persist the isolated bank and its receipt cursor together, even across a crash."""
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp)/'checkpoint'
        with pending.open('x') as out:
            json.dump(payload, out, separators=(',', ':'))
            out.flush()
            os.fsync(out.fileno())
        pending.replace(path)
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def emit(**record):
    print(json.dumps(record, sort_keys=True), flush=True)


def local(snapshot, anchor, policy, args):
    path = args.state
    with path.with_name(path.name+'.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if path.exists():
            state = json.loads(path.read_text())
            require(state['anchor'] == anchor and state['schema'] == 1, 'state belongs to another capture')
            require(state['payer'] not in snapshot['accounts'], 'not a disposable local operator')
            local_rows = state['rows']
            seq = inventory(local_rows)['sequence']
            current.verify(dict(snapshot, accounts={temporary(seq): None, **local_rows}), for_tax=True)
            require(local_rows[state['payer']]['lamports'] + state['spent'] == state['funding'],
                    'operator ledger differs')
        else:
            state = initialize(snapshot, args.funding)
            state.update(anchor=anchor, schema=1, funding=args.funding)
            store(path, state)
        bank = Bank(state, args.runner, lambda latest: store(path, latest))
        for _ in range(args.cycles):
            steps = bank.cycle(policy, lambda estimate: emit(local_plan=estimate))
            for step in steps:
                if 'receipt' in step:
                    emit(local_receipt=step['receipt'])
            if steps[-1]['plan']['decision'] == 'defer':
                break
        emit(local_transactions=bank.state['transactions'], operator_expense=bank.state['spent'],
             remaining_lamports=bank.rows[bank.payer]['lamports'], pending=bank.state['pending'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, help='existing current-format Devnet capture for offline use')
    parser.add_argument('--source', action='append', default=[], help='additional address for live read-only discovery')
    parser.add_argument('--batch', type=int, default=32, help='maximum variable sources per Recover')
    parser.add_argument('--min-credit', type=int, default=1, help='minimum estimated reserve credit in lamports')
    parser.add_argument('--allow-subsidy', action='store_true', help='allow credit smaller than operator expense')
    parser.add_argument('--local', action='store_true', help='run only the specified isolated Agave bank')
    parser.add_argument('--runner', type=Path)
    parser.add_argument('--state', type=Path, help='isolated checkpoint outside the repository')
    parser.add_argument('--cycles', type=int, choices=range(1, 11), default=1)
    parser.add_argument('--funding', type=int, default=10_000_000, help='synthetic local lamports on initial creation')
    args = parser.parse_args()
    policy = Policy(args.min_credit, not args.allow_subsidy, args.batch)
    if args.snapshot and args.source:
        parser.error('--source is only available for live read-only discovery')
    if args.local and not (args.runner and args.state and args.snapshot):
        parser.error('--local requires --snapshot, --runner and --state')
    if not args.local and (args.runner or args.state or args.cycles != 1):
        parser.error('runner, state and multiple cycles require --local')
    if args.snapshot:
        content = args.snapshot.read_bytes()
        snapshot, scan = json.loads(content), dict(scope='supplied accounts only')
    else:
        snapshot, scan = live(args.source)
    report = current.verify(snapshot, for_tax=True)
    emit(slot=report['slot'], discovery=scan, mode='isolated' if args.local else 'read-only')
    if args.local:
        local(snapshot, check.sha(content), policy, args)
    else:
        emit(plan=plan(snapshot['accounts'], disposable(snapshot['accounts']), policy))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, struct.error, subprocess.SubprocessError) as error:
        sys.exit(f'Tax bot stopped: {error}')
