"""Pure, unsigned V2 planning. All amounts are raw token units or lamports."""
from dataclasses import dataclass
from struct import pack, unpack_from

from solders.compute_budget import set_compute_unit_limit
from solders.instruction import AccountMeta, Instruction
from solders.message import Message
from solders.pubkey import Pubkey
from solders.transaction import Transaction

from tools.devnet_readback import current
from tools.devnet_readback.check import addresses, raw, require
from tools.devnet_readback.current import PPM

R = addresses()
PK = Pubkey.from_string
PREFIX = b'HTFP\x01'
VOLUME = bytes.fromhex("581b50b271ca5aba3febc35c4906d1ba4181b855375c3c35a4f0ec77157c3168")
PROTECTED = {R[n] for n in "PROGRAM MINT TOKEN2022 SYSTEM RESERVE CONFIG INVENTORY TAX_AUTHORITY CUSTODY".split()}
FEE = 5_000  # Per signed message in the isolated Agave fixture. No priority fee.
MAX_SOURCES = 32


@dataclass(frozen=True)
class Policy:
    min_credit: int = 1
    cover_fees: bool = True
    batch: int = MAX_SOURCES

    def __post_init__(self):
        require(1 <= self.batch <= MAX_SOURCES and self.min_credit >= 1, 'invalid policy')


def u64(data, at):
    return unpack_from('<Q', data, at)[0]


def data(rows, role):
    return raw(rows[R[role]])


def tax_offset(buf):
    """Match the Recover source parser, including passive Token-2022 extensions."""
    require(len(buf) >= 166 and buf[165] == 2 and buf[:32] == bytes(PK(R['MINT'])), 'token type')
    require(buf[108] in (1, 2) and buf[109:113] == bytes(4), 'token state')
    for offset in (72, 129):
        require(unpack_from('<I', buf, offset)[0] <= 1, 'option tag')
    offsets = {}
    pos = 166
    while any(buf[pos:]):
        require(pos + 4 <= len(buf), 'truncated extension')
        tag, size = unpack_from('<HH', buf, pos)
        pos += 4
        require(tag not in offsets and {2: 8, 7: 0, 8: 1, 11: 1}.get(tag) == size, 'extension')
        require(pos + size <= len(buf) and (size != 1 or buf[pos] <= 1), 'extension length/value')
        offsets[tag] = pos
        pos += size
    require(2 in offsets, 'missing withheld fee extension')
    return offsets[2]


def discover(rows):
    """Only token-account withholding can be harvested from the variable source list."""
    positive, skipped = {}, {}
    for key, row in rows.items():
        if key in PROTECTED or not row or row['owner'] != R['TOKEN2022'] or row['executable']:
            continue
        buf = raw(row)
        if buf[:32] != bytes(PK(R['MINT'])):
            continue
        try:
            require(str(PK(key)) == key, 'noncanonical address')
            fee = u64(buf, tax_offset(buf))
        except ValueError as exc:
            skipped[key] = str(exc)
            continue
        if fee:
            positive[key] = fee
    return positive, skipped


def temporary(seq):
    return str(Pubkey.find_program_address(
        [b'htfp-tmp-wsol', bytes(PK(R['MINT'])), pack('<Q', seq)], PK(R['PROGRAM']))[0])


def ix(payload, accounts, writable, signer=None):
    return Instruction(PK(R['PROGRAM']), PREFIX + payload,
                       [AccountMeta(PK(key), key == signer, key in writable) for key in accounts])


def recover(keys):
    require(len(keys) <= MAX_SOURCES and len(set(keys)) == len(keys)
            and not PROTECTED.intersection(keys), 'invalid Recover list')
    base = [R[n] for n in 'CONFIG INVENTORY MINT CUSTODY TAX_AUTHORITY TOKEN2022'.split()]
    return ix(pack('<BH', 1, len(keys)), base + list(keys), {*base[1:4], *keys})


def process(payer, seq, quantity):
    roles = 'CONFIG INVENTORY VOLUME MINT CUSTODY TAX_AUTHORITY RESERVE temp SETTLE_AUTHORITY payer TOKEN2022 LEGACY_TOKEN WSOL_MINT SYSTEM INSTRUCTIONS_SYSVAR AMM AMM_CONFIG AMM_AUTHORITY POOL VAULT_HTFP VAULT_WSOL OBSERVATION'
    keys = dict(R, temp=temporary(seq), payer=payer)
    accounts = [keys[n] for n in roles.split()]
    require(len(set(accounts)) == 22, 'aliased Process account')
    writable = {accounts[i] for i in (1, 2, 3, 4, 6, 7, 9, 18, 19, 20, 21)}
    return [ix(pack('<BQ', 3, quantity), accounts, writable, payer),
            ix(pack('<BQ', 5, seq + 1), accounts[:3] + [R['INSTRUCTIONS_SYSVAR']], set(accounts[1:3]))]


def packet(payer, instructions):
    msg = Message([set_compute_unit_limit(1_400_000), *instructions], PK(payer))
    return Transaction.new_unsigned(msg)


def batch_sources(payer, positive, limit):
    choices = sorted(positive, key=lambda k: (-positive[k], k))
    selected = []
    for key in choices[:limit]:
        if key == payer:
            continue
        tx = packet(payer, [recover(selected + [key])])
        if len(bytes(tx)) > 1232 or len(tx.message.account_keys) > 64:
            break
        selected.append(key)
    return selected


def quote(booked, x, y, rates):
    """Apply D48 to gross sale, then native withholding and BothToken fees."""
    require(all(type(v) is int for v in (booked, x, y)) and 0 < x < 2**64 and
            0 < y < 2**64 and 0 <= booked < 2**64, 'reserves or inventory')
    current.check_rates(**rates)
    lots = min(booked // 8, (x // 100) // 5)
    sale = lots * 5
    tax = (sale * 8 + 99) // 100
    net = sale - tax
    total = rates['trade'] + rates['creator']
    fees = (net * total + PPM - 1) // PPM
    creator = fees * rates['creator'] // total if total else 0
    trade = fees - creator
    output = (net - fees) * y // (x + net - fees)
    return dict(quantity=8*lots, burn=3*lots, gross_sale=sale, tax=tax, spendable_input=net,
                credit=output, protocol=trade*rates['protocol']//PPM, fund=trade*rates['fund']//PPM,
                creator=creator, trade=trade,
                residual=booked-8*lots)


def inventory(rows):
    mint, custody, inv, volume = (data(rows, k) for k in ('MINT', 'CUSTODY', 'INVENTORY', 'VOLUME'))
    require(mint[166:170] == pack('<HH', 1, 108) and mint[202:234] == bytes(PK(R['TAX_AUTHORITY']))
            and mint[260:278] == pack('<QQH', 1218, 2**64-1, 800)
            and u64(data(rows, 'CLOCK'), 16) >= 1218, 'inactive or wrong fee binding')
    require(len(inv) == 20 and inv[:10] == b'HTFPINV1\x01\0' and inv[11] == 0, 'busy inventory')
    require(len(volume) == 89 and volume[:10] == b'HTFPVOL2\x02\0' and volume[11:43] == VOLUME
            and not any(volume[43:59] + volume[67:]), 'invalid or active Volume')
    held, booked = u64(custody, 64), u64(inv, 12)
    require(booked <= held <= u64(mint, 36), 'custody mismatch')
    return dict(booked=booked, custody=held, unbooked=held-booked, sequence=u64(volume, 59),
                supply=u64(mint, 36), mint_tax=u64(mint, 234), custody_tax=u64(custody, tax_offset(custody)),
                reserve=rows[R['RESERVE']]['lamports'], basis=u64(data(rows, 'RESERVE_STORAGE'), 9))


def market(rows):
    named = {role: rows[R[role]] for role in ('POOL', 'AMM_CONFIG', 'OBSERVATION', 'VAULT_HTFP', 'VAULT_WSOL')}
    tokens = current.market_tokens(named, R)
    now = unpack_from('<q', data(rows, 'CLOCK'), 32)[0]
    pool = current.market(named, R, tokens, now, collections=False)
    rates = {name: pool[name+'Ppm'] for name in ('trade', 'creator', 'protocol', 'fund')}
    x, y = pool['HTFP']['effective'], pool['WSOL']['effective']
    return dict(x=x, y=y, cap=x//100, vault_tax=tokens['VAULT_HTFP']['withheld'],
                rates=rates, available=pool['swapEnabled'])


def plan(rows, payer, policy=Policy(), *, booked_only=False):
    """Plan at most one Recover packet and one atomic Process + Finalize packet."""
    inv = inventory(rows)
    positive, skipped = discover(rows)
    summary = dict(inventory=inv, sources=positive, skipped=skipped,
                   recoverable=sum(positive.values())+inv['mint_tax']+inv['custody_tax'])
    if not rows.get(R['POOL']):
        return dict(summary, decision='defer', reason='pool absent')
    m = market(rows)
    summary.update(market=m)
    if not m['available']:
        return dict(summary, decision='defer', reason='market unavailable')
    if not (m['rates']['trade'] or m['rates']['creator']):
        # This specific CPMM returns 6006. A zero-fee curve is well defined,
        # but avoid spending a Recover fee on a known unusable venue.
        return dict(summary, decision='defer', reason='reviewed CPMM rejects both rates zero')
    seq = inv['sequence']
    require(seq < 2**64-1, 'exhausted sequence')
    tmp = rows.get(temporary(seq))
    require(not tmp or (tmp['owner'] == R['SYSTEM'] and not tmp['executable'] and not raw(tmp)), 'occupied temporary')
    rate, threshold = unpack_from('<Qd', data(rows, 'RENT'))
    advance = max(0, int((165 + 128)*rate*threshold) - (tmp['lamports'] if tmp else 0))
    batch = batch_sources(payer, positive, policy.batch)
    amount = inv['mint_tax'] + inv['custody_tax'] + sum(positive[k] for k in batch)
    require(inv['custody'] + amount <= inv['supply'], 'impossible recovery')
    lot = quote(inv['booked'], m['x'], m['y'], m['rates'])
    expanded = quote(inv['booked'] + amount, m['x'], m['y'], m['rates'])
    # Use a second packet only if the added proceeds justify it under operator policy.
    short = lot['credit'] < policy.min_credit <= expanded['credit']
    extra_cost = FEE if policy.cover_fees and lot['credit'] and not short else 0
    if booked_only or not amount or expanded['credit'] <= lot['credit'] + extra_cost:
        batch, amount = [], 0
    else:
        lot = expanded
    fee = FEE * (1 + bool(amount))
    require(u64(data(rows, 'VAULT_HTFP'), 64) + lot['spendable_input'] < 2**64 and
            m['vault_tax'] + lot['tax'] < 2**64 and
            inv['reserve'] + (tmp['lamports'] if tmp else 0) + advance + lot['credit'] < 2**64,
            'settlement overflow')
    packets = [packet(payer, process(payer, seq, lot['quantity']))]
    if amount:
        packets.insert(0, packet(payer, [recover(batch)]))
    require(all(len(bytes(t)) <= 1232 and len(t.message.account_keys) <= 64 for t in packets), 'message limits')
    reason = None
    if not lot['credit']:
        reason = 'no positive settlement'
    elif lot['credit'] < policy.min_credit or policy.cover_fees and lot['credit'] < fee:
        reason = 'operator policy'
    return dict(summary, decision='defer' if reason else 'process', reason=reason, batch=batch,
                recover=amount, lot=lot, operator_expense=fee, refundable_advance=advance,
                gross_required=fee+advance, packet_bytes=[len(bytes(t)) for t in packets])
