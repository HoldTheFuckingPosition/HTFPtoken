"""One private Agave bank. No network client, key material or signed transactions."""
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from struct import unpack_from

from .planner import (FEE, PK, R, Policy, data, inventory, market, packet, plan, process,
                      raw, recover, require, tax_offset, temporary, u64)

ELF = 'db1c1038f538340d399d2c713fdc122ceb341dc52aa88a72a69502199ccd7657'


def system_account(lamports):
    return dict(lamports=lamports, owner=R['SYSTEM'], data=['', 'base64'], executable=False,
                rentEpoch=2**64-1, space=0)


def disposable(rows):
    # The unsigned-only SVM requires the signer meta, never a secret key.
    from solders.pubkey import Pubkey
    while True:
        key = Pubkey.new_unique()
        if key.is_on_curve() and str(key) not in rows:
            return str(key)


def initialize(snapshot, funding):
    rows = dict(snapshot['accounts'])
    payer = disposable(rows)
    require(0 <= funding < 2**64, 'invalid synthetic funding')
    rows[payer] = system_account(funding)
    return dict(rows=rows, payer=payer, spent=0, pending=None, transactions=0)


def run_packet(rows, runner, tx):
    """Execute a single canonical unsigned transaction on a copy of the input rows."""
    require(len(bytes(tx)) <= 1232 and len(tx.message.account_keys) <= 64, 'packet limits')
    require(all(bytes(sig) == bytes(64) for sig in tx.signatures), 'unsigned fixture only')
    keys = {str(k) for k in tx.message.account_keys} | {R['RENT'], R['CLOCK']}
    for role in ('PROGRAM', 'AMM', 'TOKEN2022', 'LEGACY_TOKEN'):
        if R[role] in keys:
            keys.add(R[role+'_DATA'])
    request = dict(tx=b64encode(bytes(tx)).decode(), accounts={key: rows.get(key) for key in keys})
    proc = subprocess.run([str(Path(runner).resolve())], input=json.dumps(request)+'\n',
                          text=True, capture_output=True, check=True, timeout=30)
    res = json.loads(proc.stdout)
    require(res['error'] is None, f"isolated execution refused: {res['error']}")
    require(res['fee'] == FEE * len(tx.signatures), 'fixture fee')
    return {**rows, **res['accounts']}, res


def event(logs, tag):
    items = [b64decode(line[14:], validate=True) for line in logs if line.startswith('Program data: ')]
    found = [e for e in items if e[:10] == b'HTFPEVT1\x01' + bytes([tag])]
    require(len(found) == 1, 'missing or duplicated HTFP event')
    return found[0]


def validate_recovery(before, after, chosen, logs):
    inv, new = inventory(before), inventory(after)
    n = chosen['recover']
    require(new == dict(inv, mint_tax=0, custody_tax=0, booked=inv['booked']+n,
                        custody=inv['custody']+n), 'Recover custody, booked or supply delta')
    for key in chosen['batch']:
        buf = bytearray(raw(before[key]))
        offset = tax_offset(buf)
        buf[offset:offset+8] = bytes(8)
        require(raw(after[key]) == buf, 'Recover source changed beyond withholding')
    info = event(logs, 1)
    require(unpack_from('<QQQH', info, 74) == (n, inv['booked'], new['booked'], len(chosen['batch'])),
            'Recover event')


def validate_process(before, after, chosen, logs):
    inv, new = inventory(before), inventory(after)
    lot = chosen['lot']
    seq = inv['sequence']
    require(new == dict(inv, sequence=seq+1, supply=inv['supply']-lot['burn'],
                        booked=lot['residual'], custody=inv['custody']-lot['quantity'],
                        reserve=inv['reserve']+lot['credit']), 'Process deltas')
    tmp = temporary(seq)
    require(before.get(tmp) == after.get(tmp), 'temporary not restored')
    for role, delta in [('VAULT_HTFP', lot['spendable_input']), ('VAULT_WSOL', -lot['credit'])]:
        require(u64(data(after, role), 64) == u64(data(before, role), 64)+delta, 'pool input/output')
        require(after[R[role]]['lamports']-before[R[role]]['lamports'] ==
                (delta if role == 'VAULT_WSOL' else 0), 'native vault movement')
    require(market(after)['vault_tax'] == chosen['market']['vault_tax']+lot['tax'], 'sale withholding')
    for offset, delta in [(341, 0), (357, 0), (397, 0), (349, lot['protocol']),
                          (365, lot['fund']), (405, lot['creator'])]:
        require(u64(data(after, 'POOL'), offset) == u64(data(before, 'POOL'), offset)+delta,
                'pool fee liabilities')
    first, last = event(logs, 3), event(logs, 5)
    require(first[74:106] == bytes(PK(tmp)) and first[138:170] == bytes(PK(R['RESERVE'])), 'settlement')
    require(unpack_from('<9Q', first, 202) == (seq, seq+1, lot['quantity'], lot['burn'],
            lot['gross_sale'], lot['tax'], lot['spendable_input'], chosen['market']['x'], lot['credit']),
            'Process event')
    require(u64(first, 290) == chosen['refundable_advance'] and u64(first, 354) == seq+1 and
            unpack_from('<QQ', last, 74) == (seq+1, seq+1), 'advance or nonce')


class Bank:
    def __init__(self, state, runner, checkpoint=lambda _: None):
        self.state, self.runner, self.checkpoint = state, runner, checkpoint
        image = data(self.rows, 'PROGRAM_DATA')[45:]
        require(len(image) == 224272 and sha256(image).hexdigest() == ELF, 'unexpected V2 image')

    @property
    def rows(self):
        return self.state['rows']

    @property
    def payer(self):
        return self.state['payer']

    def choose(self, policy):
        # A committed Recover is never replayed. A different sequence means
        # another caller may already have settled it. Always examine current inventory.
        pending = self.state['pending']
        observed = inventory(self.rows)
        booked_only = (pending is not None and observed['sequence'] == pending['sequence']
                       and observed['booked'] >= pending['booked'])
        chosen = plan(self.rows, self.payer, policy, booked_only=booked_only)
        if booked_only and chosen['decision'] == 'defer' and chosen.get('recoverable'):
            # Newly withheld amounts may justify a previously uneconomic lot.
            # Discover only still-positive sources, never replay a saved packet.
            chosen = plan(self.rows, self.payer, policy)
        if pending:
            chosen['resumed'] = 'confirmed booking' if booked_only else 'new inventory or sequence'
        if chosen['decision'] == 'process':
            rate, threshold = unpack_from('<Qd', data(self.rows, 'RENT'))
            reserve = int(128 * rate * threshold)
            if self.rows[self.payer]['lamports'] < chosen['gross_required'] + reserve:
                chosen.update(decision='defer', reason='operator funding')
        return chosen

    def execute(self, chosen, policy):
        require(chosen == self.choose(policy) and chosen['decision'] == 'process', 'stale or deferred plan')
        before, payer = self.rows, self.payer
        seq = chosen['inventory']['sequence']
        recovering = chosen['recover'] > 0
        instructions = ([recover(chosen['batch'])] if recovering
                        else process(payer, seq, chosen['lot']['quantity']))
        tx = packet(payer, instructions)
        after, res = run_packet(before, self.runner, tx)
        require(before[payer]['lamports'] - after[payer]['lamports'] == FEE, 'payer debit beyond network fee')
        if recovering:
            validate_recovery(before, after, chosen, res['logs'])
        else:
            validate_process(before, after, chosen, res['logs'])
        new = inventory(after)
        pending = dict(booked=new['booked'], sequence=seq) if recovering else None
        updated = dict(self.state, rows=after, pending=pending, spent=self.state['spent']+FEE,
                       transactions=self.state['transactions']+1)
        # Bank state and receipt cursor are a single atomic checkpoint.
        self.checkpoint(updated)
        self.state = updated
        return dict(operation='Recover' if recovering else 'Process+Finalize', fee=FEE,
                    cu=res['cu'], bytes=len(bytes(tx)), after=new,
                    refunded=0 if recovering else chosen['refundable_advance'])

    def cycle(self, policy=Policy(), announce=lambda _: None):
        steps = []
        chosen = self.choose(policy)
        for _ in range(2):
            announce(chosen)
            if chosen['decision'] == 'defer':
                steps.append(dict(plan=chosen))
                break
            result = self.execute(chosen, policy)
            steps.append(dict(plan=chosen, receipt=result))
            if result['operation'] != 'Recover':
                break
            chosen = self.choose(policy)
        return steps
