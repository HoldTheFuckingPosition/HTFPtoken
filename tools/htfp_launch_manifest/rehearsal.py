"""Non-deployable production-policy rehearsal inside an isolated LiteSVM."""
import argparse
from hashlib import sha256
import json
from math import isqrt
from pathlib import Path
import re
from struct import pack, unpack_from

from solders.account import Account
from solders.clock import Clock
from solders.compute_budget import set_compute_unit_limit
from solders.epoch_schedule import EpochSchedule
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.litesvm import LiteSVM
from solders.pubkey import Pubkey
from solders.system_program import ID as SYSTEM, create_account, transfer
from solders.token import ID as LEGACY
from solders.token.associated import get_associated_token_address as ata
from solders.token.state import Mint, TokenAccount, TokenAccountState
from solders.transaction import Transaction

from . import opening
from .checker import check_bytes

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/production_volume/fixtures"
TOKEN = Pubkey.from_string(opening.TOKEN_2022)
WSOL = Pubkey.from_string("So11111111111111111111111111111111111111112")
ATA = Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")
CPMM = Pubkey.from_string("CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C")
FEE_RECEIVER = Pubkey.from_string("DNXgeM9EiiaAbaWvwjHj9fQQLAX5ZsfHyvmYUNRAdNC8")
SUPPLY = 10**19
MAX = opening.U64_MAX
LABELS = ("Offline rehearsal", "LOCAL", "https://example.invalid/rehearsal.json")
METADATA = b"".join(pack("<I", len(s)) + s.encode() for s in LABELS) + bytes(4)


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def pinned(path, digest):
    data = path.read_bytes()
    need(sha256(data).hexdigest() == digest, f"unreviewed fixture: {path.name}")
    return data


def u64(data, at=64):
    return unpack_from("<Q", data, at)[0]


def pda(program, *seeds):
    return Pubkey.find_program_address([bytes(s) for s in seeds], program)[0]


def ix(program, data, accounts, writes=(), signs=()):
    return Instruction(program, data, [AccountMeta(k, k in signs, k in writes) for k in accounts])


def discriminator(name):
    return sha256(name.encode()).digest()[:8]


def mint_fields(data):
    """Decode only this rehearsal's ordered TransferFeeConfig, pointer and inline metadata."""
    need(data[44:46] == bytes([7, 1]) and data[165] == 1, "mint layout")
    offset = 166
    fields = []
    for expected in [1, 18, 19]:
        tag, size = unpack_from("<HH", data, offset)
        need(tag == expected, "mint extensions")
        fields.append(data[offset + 4:offset + 4 + size])
        offset += size + 4
    fee, pointer, metadata = fields
    need(len(fee) == 108 and len(pointer) == 64 and offset == len(data), "mint size")
    return fee, pointer, metadata


def fee_schedule(data):
    fee = mint_fields(data)[0]
    return [unpack_from("<QQH", fee, offset) for offset in (72, 90)]


def bps(data, epoch):
    older, newer = fee_schedule(data)
    return (newer if epoch >= newer[0] else older)[2]


def admit_order(mint):
    need(bytes(WSOL) < bytes(mint), "requires wSOL as token 0 for this profile")


class Bank:
    def __init__(self):
        self.vm = LiteSVM().with_sigverify(True).with_blockhash_check(True)
        self.vm.set_epoch_schedule(EpochSchedule.custom(32, 32, False))
        self.payer = Keypair()
        self.owner = self.payer.pubkey()
        # The mint is an ordinary disposable signer. Only its dependent accounts are PDAs.
        self.mint_key = Keypair()
        while bytes(self.mint_key.pubkey()) <= bytes(WSOL):
            self.mint_key = Keypair()
        self.mint = self.mint_key.pubkey()
        admit_order(self.mint)
        self.vm.airdrop(self.owner, 4_000_000_000)
        self.calls = []
        self.clock(128, 100)

    def clock(self, slot, timestamp):
        epoch = self.vm.get_epoch_schedule().get_epoch(slot)
        self.vm.set_clock(Clock(slot, 100 + (epoch - 4) * 13, epoch, epoch + 1, timestamp))
        return self.vm.get_clock()

    def data(self, key):
        return self.vm.get_account(key).data

    def send(self, label, instructions, extra=(), refusal=None):
        # Distinguish otherwise identical local probes with the transaction budget.
        instructions = [set_compute_unit_limit(900000 + len(self.calls)), *instructions]
        tx = Transaction.new_signed_with_payer(instructions, self.owner, [self.payer, *extra],
                                               self.vm.latest_blockhash())
        tx.verify()
        need(len(bytes(tx)) <= 1232, "packet length")
        result = self.vm.send_transaction(tx)
        if refusal:
            need(hasattr(result, "err") and refusal in str(result.err()), (label, str(result)))
        else:
            need(not hasattr(result, "err"), (label, str(result)))
        self.calls.append({"operation": label, "slot": self.vm.get_clock().slot,
                           "status": "REFUSED" if refusal else "OK"})
        return tx

    def associated(self, owner, mint, token):
        address = ata(owner, mint, token)
        self.send("create local ATA", [ix(ATA, bytes([1]),
                  [self.owner, address, owner, mint, SYSTEM, token], [self.owner, address], [self.owner])])
        return address

    def issue(self, tax):
        m, p = self.mint, self.owner
        # Allocate the fixed extensions, and pre-fund the later inline metadata growth.
        total = 346 + 4 + 64 + len(METADATA)
        rent = self.vm.minimum_balance_for_rent_exemption(total)
        create = create_account(dict(from_pubkey=p, to_pubkey=m, owner=TOKEN, lamports=rent, space=346))
        authority = bytes(p)
        metadata_init = discriminator("spl_token_metadata_interface:initialize_account")
        self.send("create disposable mint", [
            create,
            ix(TOKEN, bytes([26, 0, 1]) + authority + bytes([1]) + bytes(tax) + pack("<HQ", 0, MAX), [m], [m]),
            ix(TOKEN, bytes([39, 0]) + bytes(32) + bytes(m), [m], [m]),
            ix(TOKEN, bytes([20, 7]) + authority + bytes([0]), [m], [m]),
            ix(TOKEN, metadata_init + METADATA[:-4], [m, p, m, p], [m], [p]),
        ], [self.mint_key])
        self.holding = self.associated(p, m, TOKEN)
        mint_to = ix(TOKEN, pack("<BQB", 14, SUPPLY, 7), [m, self.holding, p], [m, self.holding], [p])
        self.send("issue once", [mint_to])
        raw = self.data(m)
        fee, pointer, metadata = mint_fields(raw)
        need(u64(raw, 36) == u64(self.data(self.holding)) == SUPPLY, "supply")
        need(fee[:64] == authority + bytes(tax) and fee[64:72] == bytes(8), "fee authorities")
        need(pointer == bytes(32) + bytes(m) and metadata == authority + bytes(m) + METADATA, "metadata review")
        need(raw[:36] == pack("<I", 1) + authority and raw[46:50] == bytes(4), "issuance powers")
        need(bps(raw, self.vm.get_clock().epoch) == 0, "initial fee")
        revoke = discriminator("spl_token_metadata_interface:update_the_authority") + bytes(32)
        tx = self.send("schedule and seal local authorities", [
            ix(TOKEN, bytes([6, 0, 0]), [m, p], [m], [p]),
            ix(TOKEN, bytes([26, 5]) + pack("<HQ", 800, MAX), [m, p], [m], [p]),
            ix(TOKEN, bytes([6, 4, 0]), [m, p], [m], [p]),
            ix(TOKEN, revoke, [m, p], [m], [p]),
        ])
        self.schedule_slot = self.vm.get_clock().slot
        self.schedule_tx = tx
        raw = self.data(m)
        fee, pointer, metadata = mint_fields(raw)
        need(raw[:4] == raw[46:50] == bytes(4) and fee[:64] == bytes(32) + bytes(tax), "revocation")
        need(metadata == bytes(32) + bytes(m) + METADATA and pointer == bytes(32) + bytes(m),
             "metadata and pointer must both be immutable")
        epoch = self.vm.get_epoch_schedule().get_epoch(self.schedule_slot)
        need(fee_schedule(raw) == [(epoch, MAX, 0), (epoch + 2, MAX, 800)], "actual activation epoch")
        self.send("reject further issuance", [mint_to], refusal="Custom(5)")
        need(self.data(m) == raw and u64(self.data(self.holding)) == SUPPLY, "extra issuance")
        return raw

    def initialize_pool(self, witness, create):
        self.send("fund BothToken pool at zero", [witness, create])

    def zero_transfer(self, to, amount):
        need(amount >= 13, "positive fee witness at 800 bps")
        return ix(TOKEN, pack("<BBQBQ", 26, 1, amount, 7, 0), [self.holding, self.mint, to, self.owner],
                  [self.holding, to], [self.owner])


def derive(program, mint):
    admit_order(mint)
    config = pda(CPMM, b"amm_config", bytes(2))
    pool = pda(CPMM, b"pool", config, WSOL, mint)
    return {
        "program_data": pda(Pubkey.from_string("BPFLoaderUpgradeab1e11111111111111111111111"), program),
        "reserve": pda(program, b"sol-vault"),
        **{seed: pda(program, seed.encode(), mint) for seed in (
            "htfp-tax-authority", "htfp-tax-custody", "htfp-config", "htfp-inventory",
            "htfp-volume", "htfp-settle-auth", "htfp-reserve-storage")},
        "config": config, "pool": pool, "authority": pda(CPMM, b"vault_and_lp_mint_auth_seed"),
        "lp": pda(CPMM, b"pool_lp_mint", pool),
        "vault0": pda(CPMM, b"pool_vault", pool, WSOL),
        "vault1": pda(CPMM, b"pool_vault", pool, mint),
        "observation": pda(CPMM, b"observation", pool),
    }


def attach_market(bank, keys, fixture):
    """Use only the retained isolated 2500/500 fixture. No HTTP transport."""
    config = pinned(fixture / "chain-config.bin", "be8d13d1a6def925af32187937fde9ef21d2d7ca5efb1c6e1fd6611b3f12cfe1")
    need((config[9], u64(config, 12), u64(config, 108)) == (0, 2500, 500), "CPMM profile")
    for address, name, digest in (
        (CPMM, "cpmm", "c383e1c5b1f578f3d1bf42f12360fca67225b9adda0f3b6c293ad0d6b966818d"),
        (LEGACY, "legacy", "8190d3f7ceb6cb7a7a8d8924bff89f9f611e15ce1f806f2b6237f3311a98f697"),
        (TOKEN, "token2022", "15a2e615a42e20f31714bbaaee43002ae6f1cda2e8d7118243117ab3c1342e2d"),
    ):
        image = pinned(fixture / "mainnet-read-002" / f"mainnet-{name}.payload.so", digest)
        bank.vm.add_program(address, image)
    rent = bank.vm.minimum_balance_for_rent_exemption
    # Synthetic mint layout and funded, empty native receiver in this local bank only.
    bank.vm.set_account(keys["config"], Account(rent(len(config)), config, CPMM))
    bank.vm.set_account(WSOL, Account(rent(82), bytes(Mint(None, 0, 9, True, None)), LEGACY))
    receiver = TokenAccount(WSOL, Keypair().pubkey(), 0, None, TokenAccountState.Initialized, rent(165), 0, None)
    bank.vm.set_account(FEE_RECEIVER, Account(rent(165), bytes(receiver), LEGACY))


def fund_cpmm(bank, k, marketing, opening_time, lamports, quantity):
    p = bank.owner
    wrapped = bank.associated(p, WSOL, LEGACY)
    lp_ata = ata(p, k["lp"], LEGACY)
    create = ix(CPMM, discriminator("global:initialize_v2") + pack("<QQQBB", lamports, quantity, opening_time, 1, 0),
                [p, k["config"], k["authority"], k["pool"], WSOL, bank.mint, k["lp"],
                 wrapped, bank.holding, lp_ata, k["vault0"], k["vault1"], FEE_RECEIVER, k["observation"],
                 LEGACY, LEGACY, TOKEN, ATA, SYSTEM],
                [p, k["pool"], k["lp"], wrapped, bank.holding, lp_ata, k["vault0"], k["vault1"],
                 FEE_RECEIVER, k["observation"]], [p])
    bank.send("wrap contributor pool share", [
        transfer(dict(from_pubkey=p, to_pubkey=wrapped, lamports=lamports)),
        ix(LEGACY, bytes([17]), [wrapped], [wrapped]),
    ])
    # The last 13 raw marketing units enforce the expected zero rate in the very same packet.
    bank.initialize_pool(bank.zero_transfer(marketing, 13), create)
    pool = bank.data(k["pool"])
    need(pool[8:72] == bytes(k["config"]) + bytes(p), "CPMM creator")
    need(pool[72:232] == b"".join(bytes(x) for x in (k["vault0"], k["vault1"], k["lp"], WSOL, bank.mint)),
         "pool vault order")
    need(pool[389:391] == bytes([0, 1]) and u64(pool, 373) == opening_time, "BothToken and opening")
    need(u64(bank.data(k["vault0"])) == lamports and u64(bank.data(wrapped)) == 0, "SOL split")
    need(u64(bank.data(k["vault1"])) == quantity and bank.data(k["vault1"])[-8:] == bytes(8), "net funding")
    lp = isqrt(quantity * lamports) - 100
    need(lp == u64(bank.data(k["lp"]), 36) == u64(bank.data(lp_ata)), "LP received")
    need(bank.vm.get_clock().unix_timestamp < opening_time, "late pool creation")
    creation_fee = u64(bank.data(FEE_RECEIVER))
    need(creation_fee == u64(bank.data(k["config"]), 36), "creation cost outside contributions")
    return {"received_lp": lp, "created_before_open": True, "fee_lamports": creation_fee}


def trade_probe(bank, k, bound):
    opening_time = int(bound["minimum_open_time_s"])
    wrapped = ata(bank.owner, WSOL, LEGACY)
    amount = 100_000
    bank.send("wrap synthetic trading funds", [
        transfer(dict(from_pubkey=bank.owner, to_pubkey=wrapped, lamports=amount)),
        ix(LEGACY, bytes([17]), [wrapped], [wrapped]),
    ])
    h, w = u64(bank.data(k["vault1"])), u64(bank.data(k["vault0"]))
    fees = (amount * (2500 + 500) + 999999) // 10**6
    gross = (amount - fees) * h // (w + amount - fees)
    withholding = (gross * 8 + 99) // 100
    net = gross - withholding
    swap = ix(CPMM, discriminator("global:swap_base_input") + pack("<QQ", amount, net),
              [bank.owner, k["authority"], k["config"], k["pool"], wrapped, bank.holding, k["vault0"],
               k["vault1"], LEGACY, TOKEN, WSOL, bank.mint, k["observation"]],
              [k["pool"], wrapped, bank.holding, k["vault0"], k["vault1"], k["observation"]], [bank.owner])
    for label in ("zero rate", "active rate"):
        bank.send(f"reject before open at {label}", [swap], refusal="Custom(6000)")
        need(u64(bank.data(k["vault0"])) == w and u64(bank.data(k["vault1"])) == h, "early trade")
        if label == "zero rate":
            bank.clock(int(bound["first_activation_slot"]), 126)
            need(bps(bank.data(bank.mint), bank.vm.get_clock().epoch) == 800, "activation")
    bank.clock(bank.schedule_slot + (opening_time - 100) * 5 // 2, opening_time)
    need(bps(bank.data(bank.mint), bank.vm.get_clock().epoch) == 800, "first trade tax")
    bank.send("first local swap at opening", [swap])
    pool = bank.data(k["pool"])
    need(u64(bank.data(bank.holding)) == net and u64(bank.data(bank.holding), -8) == withholding, "net HTFP")
    need(u64(bank.data(k["vault1"])) == h - gross and u64(bank.data(k["vault0"])) == w + amount, "vault delta")
    need([u64(pool, i) for i in (341, 357, 397)] == [30, 10, 50], "fee liabilities")
    need(u64(bank.data(wrapped)) == 0, "wrapped SOL debit")
    return {"input_wsol": amount, "gross": gross, "withheld": withholding, "received": net,
            "creator": 50, "protocol": 30, "fund": 10, "closed_before_activation": True,
            "closed_at_activation": True, "execution_second": opening_time}


def opening_bound(bank, keys, *, dossier=False):
    """Feed the observed local schedule into the existing conditional Tower model."""
    anchor = bank.clock(bank.schedule_slot + 1, 101)
    mint = bank.data(bank.mint)
    older, newer = fee_schedule(mint)
    geometry = bank.vm.get_epoch_schedule()
    last = geometry.get_first_slot_in_epoch(newer[0]) - 1
    def proof(data):
        return sha256(bytes(data)).hexdigest()

    # Finality flags are synthetic assumptions for this isolated, single-bank model.
    doc = {
        "schema": opening.SCHEMA, "genesis_hash": str(bank.vm.latest_blockhash()),
        "market_identity_sha256": proof(bytes(CPMM) + bytes(keys["pool"]) + bytes(bank.mint)),
        "runtime": {
            "profile": opening.PROFILE, "agave_commit": opening.AGAVE_COMMIT,
            "max_slot_duration_ns": "400000000", "covered_from_slot": str(bank.schedule_slot),
            "covered_through_slot": str(last), "coverage_evidence_sha256": proof(b"synthetic Tower profile"),
        },
        "epoch_schedule": {
            "first_normal_slot": "0", "first_normal_epoch": "0", "warmup": False,
            "slots_per_epoch": str(geometry.slots_per_epoch), "evidence_sha256": proof(geometry),
        },
        "fee_schedule_receipt": {
            "landed_slot": str(bank.schedule_slot), "mint": str(bank.mint),
            "signature": str(bank.schedule_tx.signatures[0]), "successful_and_finalized": True,
            "basis_points": "800", "maximum_fee_base": str(MAX), "evidence_sha256": proof(bank.schedule_tx),
        },
        "anchor": {
            "slot": str(anchor.slot), "epoch": str(anchor.epoch), "finalized": True,
            "epoch_start_timestamp_s": str(anchor.epoch_start_timestamp),
            "unix_timestamp_s": str(anchor.unix_timestamp), "clock_evidence_sha256": proof(anchor),
            "official_pool_absent": bank.vm.get_account(keys["pool"]) is None,
        },
        "mint": {
            "address": str(bank.mint), "program": str(TOKEN), "decimals": str(mint[44]),
            "observed_slot": str(anchor.slot), "older_basis_points": str(older[2]),
            "newer_basis_points": str(newer[2]), "newer_epoch": str(newer[0]),
            "newer_maximum_fee_base": str(newer[1]), "fee_configuration_authority": None,
            "evidence_sha256": proof(mint),
        },
    }
    bound = opening.calculate(doc)
    doc["proposed_open_time_s"] = bound["minimum_open_time_s"]
    for change, code in (
        ({"proposed_open_time_s": bound["maximum_pre_activation_clock_s"]}, "OPEN_TIME_OUTSIDE_PROVED_RANGE"),
        ({"funding_observation": {"slot": str(last + 1), "unix_timestamp_s": "126"}},
         "FUNDING_OUTSIDE_ACTIVE_ZERO_WINDOW"),
    ):
        try:
            opening.calculate({**doc, **change})
        except opening.OpeningError as exc:
            need(str(exc).startswith(code + ":"), code)
        else:
            raise ValueError(f"unsafe opening accepted: {code}")
    now = bank.clock(anchor.slot + 1, 102)
    doc["funding_observation"] = {"slot": str(now.slot), "unix_timestamp_s": str(now.unix_timestamp)}
    bound = opening.calculate(doc)
    if dossier:
        return doc
    return {k: v for k, v in bound.items() if k not in (
        "mint", "dossier_sha256", "market_identity_sha256", "genesis_hash")}


def compare_bindings(program, mint, data):
    """Reject reuse of either existing processor profile as a production binding."""
    dev = ROOT / "programs/htfp-devnet-processor"
    pinned(dev / "src/metadata_mint.rs", "1d88153e52f041414993e2aa8785497eeac54a3b1319cfe32a283542d77ebc76")
    pinned(dev / "src/devnet_profile.rs", "8979a612c351539e4ced5d19d156086b7ee2bb38cebcaeb65abb00c977a3c9fd")
    seeds = {"MINT": "htfp-devnet1-mint-v1", "GENESIS_HOLDING": "htfp-devnet1-holding-v1"}
    binding = (dev / "src/lib.rs").read_text()
    for seed in seeds.values():
        need(f'Pubkey::create_with_seed(&INITIALIZER,"{seed}",&TOKEN2022)' in binding,
             "review bootstrap address derivation")
    for filename, digest, creator, active in (
        (dev / "profiles/isolated-devnet-v2-2500-2500.rs",
         "62fd3474093bf2796a393f256711ca5395d221875525a70efb682ca709656c99", 2500, 1218),
        (FIXTURES / "test-market-profile.rs",
         "9b02a742992787656ea704993b33f027d0e36215e6aef26e85a179044d2d162e", 500, 1210),
    ):
        src = pinned(filename, digest).decode()
        ids = {role: Pubkey.from_bytes(bytes(map(int, values.split(",")))) for role, values in
               re.findall(r"const (\w+):Pubkey=Pubkey::new_from_array\(\[([\d, ]+)\]", src)}
        rates = dict(re.findall(r"const (\w+):u64=\s*(\d+);", src))
        need(tuple(int(rates[r]) for r in ("TRADE_PPM", "CREATOR_PPM", "ACTIVE_EPOCH")) ==
             (2500, creator, active), "fixture mix")
        need(ids["MINT"] != mint and active != fee_schedule(data)[1][0], "fixture identity or epoch reused")
        for role, seed in seeds.items():
            need(Pubkey.create_with_seed(ids["INITIALIZER"], seed, TOKEN) == ids[role],
                 f"bootstrap seed mismatch for {role}")
        if creator == 500:
            need(ids["PROGRAM"] == program and ids["AMM"] == CPMM and
                 ids["AMM_CONFIG"] == pda(CPMM, b"amm_config", bytes(2)), "production-intent profile")
        else:
            need(ids["PROGRAM"] != program, "Devnet program reused")
    old = pinned(FIXTURES / "mint-e1216.bin", "efb2a36b761b618fd22683f5683e71e001d753f79d1379c46c3b2bebc4eb6b09")
    prior = mint_fields(old)[2]
    need(len(old) == 459 and prior[:32] != bytes(32) and prior[64:] != METADATA and
         fee_schedule(old) == [(1216, MAX, 0), (1218, MAX, 800)], "bootstrap conflict")
    return {
        "fixed_seeds_in_both_profiles": seeds,
        "synthetic_derivation": "disposable mint signer and associated holding account",
        "devnet_incompatible": ["program and mint", "creator 2500", "E1216/E1218",
                                "fixed Hold The Fucking Position / HTFP, empty URI, initializer can update"],
        "local_2500_500_incompatible": ["fixture mint and market", "E1208/E1210", "same bootstrap metadata guard"],
        "release": "OPEN: requires a dedicated genesis, reviewed final metadata and immutable permissions",
    }


def d48(balance, liabilities):
    effective = balance - sum(liabilities)
    need(effective > 0 and min(liabilities) >= 0, "effective reserve")
    limit = effective // 100
    q = limit // 5 * 8
    need(q > 0 and 5 * (q // 8) <= limit < 5 * ((q + 8) // 8), "gross lot boundary")
    return {"effective": effective, "maximum_gross": limit, "largest_q": q,
            "burn": 3 * (q // 8), "gross_sale": 5 * (q // 8)}


def run(fixture):
    raw = Path(__file__).with_name("EXAMPLE.json").read_bytes()
    code, report = check_bytes(raw)
    need(code == 0 and report["production_readiness"] == "NOT_ASSESSED", "launch checker")
    example = json.loads(raw)
    need(example["market"]["creator_fee_mode"] == "BothToken", "creator fee mode")
    identity = example["identity"]
    program = Pubkey.from_string(identity["program_id"])
    bank = Bank()
    k = derive(program, bank.mint)
    need(len(set(k.values())) == len(k) and str(k["reserve"]) == identity["reserve"], "D33 or PDA collision")
    attach_market(bank, k, fixture)
    mint = bank.issue(k["htfp-tax-authority"])
    conflicts = compare_bindings(program, bank.mint, mint)
    bound = opening_bound(bank, k)
    need(bps(mint, bank.vm.get_clock().epoch) == 0, "missed funding window")
    contributions = (200_000_000, 300_000_000)
    raised = sum(contributions)
    pool_sol, reserve_sol = raised * 80 // 100, raised * 20 // 100
    technical = bank.vm.minimum_balance_for_rent_exemption(0)
    need(bank.vm.get_account(k["reserve"]) is None, "reserve occupied")
    bank.send("reserve funding", [
        transfer(dict(from_pubkey=bank.owner, to_pubkey=k["reserve"], lamports=amount))
        for amount in (technical, reserve_sol)])
    need(bank.vm.get_balance(k["reserve"]) - technical == reserve_sol, "reserve basis")
    amounts = [SUPPLY * 55 // 100 * part // raised for part in contributions] + [SUPPLY // 20] * 2
    recipients = [bank.associated(Keypair().pubkey(), bank.mint, TOKEN) for _ in amounts]
    need(len(set(recipients + [bank.holding])) == 5, "distinct destinations")
    bank.send("distribute at zero", [bank.zero_transfer(who, amount - (13 if who == recipients[-1] else 0))
                                   for who, amount in zip(recipients, amounts)])
    quantity = SUPPLY * 35 // 100
    pool = fund_cpmm(bank, k, recipients[-1], int(bound["minimum_open_time_s"]), pool_sol, quantity)
    for address, amount in zip(recipients, amounts):
        need(u64(bank.data(address)) == amount and u64(bank.data(address), -8) == 0, "recipient net or withholding")
    need(u64(bank.data(bank.holding)) == 0 and quantity + sum(amounts) == SUPPLY, "supply reconciliation")
    need(bank.data(bank.mint) == mint, "issuance or metadata drift")
    funded = {"lge": sum(amounts[:2]), "pool": quantity, "team": amounts[2], "marketing": amounts[3]}
    example["allocation"].update({f"{name}_base_units": str(value) for name, value in funded.items()})
    example["funding"].update(raised_lamports=str(raised), pool_lamports=str(pool_sol), reserve_lamports=str(reserve_sol))
    example["mint"].update(scheduling_epoch=bound["scheduling_epoch"], activation_epoch=bound["activation_epoch"])
    example["identity"].update(metadata_mutability="IMMUTABLE")
    need(check_bytes(json.dumps(example).encode())[0] == 0, "synthetic ledger contradiction")
    bank.clock(int(bound["last_pre_activation_slot"]), 125)
    need(bps(mint, bank.vm.get_clock().epoch) == 0, "expiry boundary")
    probe = trade_probe(bank, k, bound)
    bank.send("reject stale zero-fee distribution", [bank.zero_transfer(recipients[-1], 13)], refusal="Custom(32)")
    need(bank.data(bank.mint) == mint and u64(bank.data(bank.holding)) == probe["received"], "late transfer")
    return {
        "scope": "SYNTHETIC_OFFLINE_ONLY", "deployment": False, "production_readiness": "NOT_ASSESSED",
        "example": {"exit": code, "open": len(report["open_items"]), "unverified": len(report["unverified_assertions"])},
        "bindings": conflicts, "supply": u64(mint, 36), "decimals": mint[44],
        "metadata": {"synthetic": LABELS, "pointer_authority": None, "update_authority": None},
        "schedule": fee_schedule(mint), "opening": bound, "allocations": funded, "distributor_after_funding": 0,
        "contributions": contributions, "participant_allocations": amounts[:2],
        "sol": {"raised": raised, "pool": pool_sol, "backing": reserve_sol, "technical": technical},
        "pool": pool, "market_ppm": {"trade": 2500, "creator": 500, "mode": "BothToken"},
        "lock_before_open": "OPEN: LP available before opening, Locker acceptance unverified",
        "final_authorities": {"mint": None, "freeze": None, "fee_configuration": None,
                              "withdraw_withheld": "derived PDA only", "program_upgrade": "OPEN"},
        "first_trade": probe, "d48_before_trade": d48(quantity, (0, 0, 0)),
        "d48_after_trade": d48(u64(bank.data(k["vault1"])), [u64(bank.data(k["pool"]), i) for i in (349, 365, 405)]),
        "bank_actions": [row for row in bank.calls if row["operation"] != "create local ATA"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-root", required=True, type=Path, help="retained offline CPMM fee profile")
    print(json.dumps(run(parser.parse_args().fixture_root), indent=2))
