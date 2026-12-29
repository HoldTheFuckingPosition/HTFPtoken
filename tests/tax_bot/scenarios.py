"""Reproducible, isolated Devnet V2 scenarios. No public signers, RPC or writes."""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import sys
import tempfile

from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.system_program import transfer
from solders.transaction import Transaction

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.devnet_readback import current
from tools.tax_bot.__main__ import store
from tools.tax_bot.local import Bank, disposable, initialize, run_packet, system_account, validate_process
from tools.tax_bot.planner import (FEE, PK, R, Policy, data, inventory, ix, packet, plan,
                                   raw, require, temporary, u64)


def amend(row, offset, change):
    b = bytearray(raw(row))
    b[offset:offset+len(change)] = change
    return dict(row, data=[b64encode(b).decode(), 'base64'])


def local_tx(rows, runner, disposable_key, instructions):
    """Check the disposable signature, then feed zero signatures to the isolated SVM."""
    unsigned = packet(str(disposable_key.pubkey()), instructions)
    signed = Transaction([disposable_key], unsigned.message, Hash.default())
    signed.verify()
    require(signed.message == unsigned.message, 'local signing changed the transaction')
    return run_packet(rows, runner, unsigned)[0]


def holder_fork(snapshot):
    # Move part of a captured holder's fixture balance into a disposable
    # fixture account without changing aggregate supply or withholding.
    rows = dict(snapshot['accounts'])
    holder = Keypair()
    owner = str(holder.pubkey())
    source = disposable(rows)
    original = rows[R['participant-one-ata']]
    amount = 1_500_000_000_000_000_000
    total = u64(raw(original), 64)
    require(total >= amount and u64(raw(original), len(raw(original))-8) == 0, 'holder fixture')
    rows[R['participant-one-ata']] = amend(original, 64, pack('<Q', total-amount))
    rows[source] = amend(original, 32, bytes(holder.pubkey()) + pack('<Q', amount))
    rows[owner] = system_account(20_000_000)
    return rows, holder, source


def activity(snapshot, runner):
    rows, holder, source = holder_fork(snapshot)
    def transfer_checked(dst, amount):
        accounts = [AccountMeta(PK(source), False, True), AccountMeta(PK(R['MINT']), False, False),
                    AccountMeta(PK(dst), False, True), AccountMeta(holder.pubkey(), True, False)]
        return Instruction(PK(R['TOKEN2022']), pack('<BQB', 12, amount, 7), accounts)
    peer = R['participant-two-ata']
    harvest = Instruction(PK(R['TOKEN2022']), bytes([26, 4]),
                          [AccountMeta(PK(a), False, True) for a in [R['MINT'], peer]])
    return local_tx(rows, runner, holder, [
        transfer_checked(peer, 500_000_000_000_000), harvest,
        transfer_checked(R['CUSTODY'], 2_000_000_000_000_000),
        transfer_checked(peer, 1_000_000_000_000_000_000)])


def recovery_restart(snapshot, runner):
    policy = Policy()
    state = initialize(snapshot, 50_000_000)
    original = plan(state['rows'], state['payer'])
    state['rows'] = {**activity(snapshot, runner), state['payer']: state['rows'][state['payer']]}
    with tempfile.TemporaryDirectory() as td:
        cursor = Path(td)/'isolated.json'
        bank = Bank(state, runner, lambda update: store(cursor, update))
        funded = bank.choose(policy)
        require(funded['decision'] == 'process' and funded['lot']['credit'] > 2*FEE, 'positive batch')
        require(funded['inventory']['mint_tax'] >= 40_000_000_000_000 and
                funded['inventory']['custody_tax'] >= 160_000_000_000_000 and
                funded['inventory']['unbooked'] >= 1_840_000_000_000_000, 'mixed withholding')
        first = bank.execute(funded, policy)
        require(first['operation'] == 'Recover', 'expected a recoverable lot')
        del bank
        restarted = Bank(json.loads(cursor.read_bytes()), runner, lambda update: store(cursor, update))
        pool = restarted.rows.pop(R['POOL'])
        outage = restarted.cycle(policy)
        require(outage[0]['plan']['reason'] == 'pool absent' and restarted.state['transactions'] == 1,
                'no public pool dependency for already booked inventory')
        restarted.rows[R['POOL']] = pool
        # The confirmed state survives a restart. No second Recover for the same lot.
        finish = restarted.cycle(policy)
        require(len(finish) == 1 and finish[0]['receipt']['operation'] == 'Process+Finalize',
                'duplicate Recover after restart')
        require(restarted.state['transactions'] == 2, 'unexpected duplicate')
        sale = finish[0]['plan']['lot']
        second = restarted.cycle(policy)
        require(second[0]['plan']['sources'][R['VAULT_HTFP']] == sale['tax'], 'previous sale tax')
        require(second[0]['receipt']['operation'] == 'Recover'
                and second[1]['receipt']['operation'] == 'Process+Finalize', 'second cycle')
        require(finish[0]['plan']['market']['cap'] != second[0]['plan']['market']['cap'], 'cap not refreshed')
        require(sale['gross_sale'] <= finish[0]['plan']['market']['cap'] < sale['gross_sale']+5, 'D48 lot')
        require(restarted.state['spent'] == 4*FEE and restarted.state['transactions'] == 4, 'cost')
        return dict(start=original, after_synthetic_activity=funded, recovered=first, outage=outage,
                    after_restart=finish, second_cycle=second, operator_fees=restarted.state['spent'])


def competing(snapshot, runner):
    rows = activity(snapshot, runner)
    primary = Bank(initialize(dict(accounts=rows), 20_000_000), runner)
    policy = Policy()
    stale = primary.choose(policy)
    alternative = Bank(initialize(dict(accounts=primary.rows), 20_000_000), runner)
    stopped = Bank(initialize(dict(accounts=primary.rows), 0), runner)
    refusal = stopped.cycle(policy)[0]['plan']
    require(refusal['reason'] == 'operator funding' and stopped.state['spent'] == 0, 'unfunded')
    other = alternative.cycle(policy)
    require(other[-1]['receipt']['operation'] == 'Process+Finalize', 'other caller')
    primary.state['rows'] = alternative.rows
    try:
        primary.execute(stale, policy)
    except ValueError as exc:
        require(str(exc) == 'stale or deferred plan' and primary.state['spent'] == 0, 'stale result')
    else:
        raise ValueError('stale plan was accepted')
    return dict(unfunded=refusal['reason'], stale_refusal=True, stale_plan_fees=primary.state['spent'],
                alternative=other, fresh=primary.choose(policy))


def changed_market(snapshot, runner):
    """Reallocate the same total after booking. No admin instruction or external service."""
    rows = activity(snapshot, runner)
    cfg, pool = R['AMM_CONFIG'], R['POOL']
    rows[cfg] = amend(amend(rows[cfg], 12, pack('<Q', 2500)), 108, pack('<Q', 2500))
    bank = Bank(initialize(dict(accounts=rows), 20_000_000), runner)
    policy = Policy()
    require(bank.execute(bank.choose(policy), policy)['operation'] == 'Recover', 'booking')
    stale = bank.choose(policy)
    original = bank.rows[pool]
    bank.rows[pool] = amend(original, 329, bytes([raw(original)[329] | 4]))
    require(bank.choose(policy)['reason'] == 'market unavailable', 'paused market')
    bank.rows[pool] = original
    bank.rows[cfg] = amend(amend(bank.rows[cfg], 12, pack('<QQQ', 1000, 130000, 50000)),
                           108, pack('<Q', 4000))
    fresh = bank.choose(policy)
    require(stale['lot']['credit'] == fresh['lot']['credit'] and
            stale['lot']['creator'] != fresh['lot']['creator'], 'fee reallocation')
    try:
        bank.execute(stale, policy)
    except ValueError as exc:
        require(str(exc) == 'stale or deferred plan' and bank.state['transactions'] == 1, 'stale check')
    else:
        raise ValueError('stale liability split accepted')
    before = bank.rows
    receipt = bank.execute(fresh, policy)
    require(receipt['operation'] == 'Process+Finalize', 'duplicate booking')

    # Corrupt only the allocation in a copy of the receipt. Leave price,
    # total fees, reserve credit, balances and the executed bank untouched.
    settled = data(bank.rows, 'POOL')
    shifted = amend(bank.rows[pool], 349, pack('<Q', u64(settled, 349)+1))
    shifted = amend(shifted, 365, pack('<Q', u64(settled, 365)-1))
    try:
        validate_process(before, {**bank.rows, pool: shifted}, fresh, [])
    except ValueError as exc:
        require(str(exc) == 'pool fee liabilities', 'unexpected mismatch')
    else:
        raise ValueError('wrong liability deltas accepted')
    return dict(prior=stale['lot'], revised=fresh['lot'], settlement=receipt, stale_refused=True,
                paused_deferred=True, wrong_allocation_refused=True)


def deposit_and_redeem(snapshot, runner):
    rows, holder, source = holder_fork(snapshot)
    # No bot, no live market, and a distinct ordinary System payment.
    del rows[R['POOL']]
    donor = Keypair()
    donor_key, holder_key = str(donor.pubkey()), str(holder.pubkey())
    rows[donor_key] = system_account(2_000_000)
    payment = 3510
    transfer_ix = transfer(dict(from_pubkey=donor.pubkey(), to_pubkey=PK(R['RESERVE']), lamports=payment))
    paid = local_tx(rows, runner, donor, [transfer_ix])
    require({k for k in rows.keys() | paid.keys() if rows.get(k) != paid.get(k)}
            == {donor_key, R['RESERVE']}, 'deposit changed unrelated accounts')
    require(rows[donor_key]['lamports']-paid[donor_key]['lamports'] == payment+FEE, 'payment fee')
    before, after = inventory(rows), inventory(paid)
    require(after == dict(before, reserve=before['reserve']+payment), 'deposit book delta')
    amount = 10**17
    def redemption(inv):
        return amount * (inv['reserve']-inv['basis']) // inv['supply']
    prior, current_quote = redemption(before), redemption(after)
    roles = [R['CONFIG'], R['INVENTORY'], R['MINT'], source, R['RESERVE'], donor_key, holder_key,
             R['TOKEN2022'], R['SYSTEM'], R['RESERVE_STORAGE']]
    def redeem(minimum):
        instruction = ix(pack('<BQQ', 2, amount, minimum)+bytes(donor.pubkey())+bytes(2),
                         roles, set(roles[1:6]), holder_key)
        return local_tx(paid, runner, holder, [instruction])
    try:
        redeem(current_quote + 1)
    except ValueError as exc:
        require('InstructionError(1, Custom(7009))' in str(exc), 'wrong minimum error')
    else:
        raise ValueError('excessive redemption minimum accepted')
    final = redeem(current_quote)
    require(final[donor_key]['lamports']-paid[donor_key]['lamports'] == current_quote, 'payee')
    require(u64(raw(paid[source]), 64)-u64(raw(final[source]), 64) == amount, 'holder')
    end = inventory(final)
    require(end == dict(after, reserve=after['reserve']-current_quote, supply=after['supply']-amount),
            'holder redemption without bot')
    return dict(payment=payment, payer_fee=FEE, before=before, after_payment=after, burn=amount,
                excessive_minimum_rejected=current_quote+1, minimum_error=7009,
                quote_before=prior, quote_after=current_quote, payout=current_quote, after_redemption=end)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--runner', type=Path, required=True)
    args = parser.parse_args()
    snapshot = json.loads(args.snapshot.read_bytes())
    report = current.verify(snapshot)
    print(json.dumps(dict(mode='isolated Agave 4.2, synthetic local actors and activity',
                          slot=report['slot'], snapshot_sha256=sha256(args.snapshot.read_bytes()).hexdigest(),
                          program=report['images']['PROGRAM'],
                          cycles=recovery_restart(snapshot, args.runner),
                          competing=competing(snapshot, args.runner),
                          changed_market=changed_market(snapshot, args.runner),
                          external_payment=deposit_and_redeem(snapshot, args.runner)), indent=2))


if __name__ == '__main__':
    main()
