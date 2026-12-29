"""One isolated signed launch, permissionless settlements and independent redemption.

Every actor is disposable. This module has no RPC client, key file or deployment
path. The offline binding must match the generated synthetic fixture.
"""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack_from
import sys
from unittest.mock import patch

from solders.account import Account
from solders.compute_budget import set_compute_unit_limit
from solders.epoch_schedule import EpochSchedule
from solders.instruction import Instruction
from solders.keypair import Keypair
from solders.litesvm import LiteSVM
from solders.pubkey import Pubkey
from solders.system_program import create_account, transfer
from solders.transaction import Transaction

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.htfp_launch_manifest import rehearsal as r, release
from tools.htfp_launch_manifest.rehearsal import (
    ATA, LEGACY, MAX, SUPPLY, SYSTEM, TOKEN, WSOL, ata, bps, discriminator, ix, need, pda, u64,
)

key = Pubkey.from_string
PROGRAM = key("CseQKCWvi4EA2o3oa11Age4p4xKWSLuzjWCzitASrPJu")
LOADER = key("BPFLoaderUpgradeab1e11111111111111111111111")
CP = key("DRaycpLY18LhpbydsBWbVJtxpNv9oXPgjRSfpF2bWpYb")
RECEIVER = key("3oE58BKVt8KuYkGxx8zBojugnymWmBiyafWgMrnb6eYy")
LOCKER = key("DRay25Usp3YJAi7beckgpGUC7mGJ2cR1AVPxhYfwVCUX")
META = key("metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s")
RENT = key("SysvarRent111111111111111111111111111111111")
MEMO = key("MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr")
SYSVAR = key("Sysvar1nstructions1111111111111111111111111")
IMAGES = {
    TOKEN: "b781b71d230a9910de4d3c103e72608f597fc73c83ee207242ac82b708382a6a",
    LEGACY: "8190d3f7ceb6cb7a7a8d8924bff89f9f611e15ce1f806f2b6237f3311a98f697",
    CP: "30a9273dda17d7b3513889af1dab1185d9facc4756a6edf36c42f30ba228d8d1",
    LOCKER: "10ddd2110bd4c635952390703d654af755f0182069282bce421634d47ed97745",
    META: "bb0842f6d5740eabe8f9fb3b723b9ecd89cadf9f48ef9ad6a9dc6cfa8a9658e4",
}
LABELS = ["Hold The Fucking Position", "HTFP", "https://example.invalid/htfp-release.json"]
METADATA = b"".join(pack("<I", len(s)) + s.encode() for s in LABELS) + bytes(4)


def actor(label):
    return Keypair.from_seed(sha256(b"HTFP-local-only-v1:" + label.encode()).digest())


def address(label):
    return actor(label).pubkey()


def htfp(tag, keys=(), writable=(), signers=(), payload=b""):
    return ix(PROGRAM, b"HTFP\x01" + bytes([tag]) + payload, keys, writable, signers)


def sol(sender, recipient, n):
    return transfer(dict(from_pubkey=sender, to_pubkey=recipient, lamports=n))


def withholding(n):
    return (n * 8 + 99) // 100


class ReleaseBank(r.Bank):
    def __init__(self, snapshot, elf):
        self.vm = LiteSVM().with_sigverify(True).with_blockhash_check(True)
        self.vm.set_epoch_schedule(EpochSchedule.custom(32, 32, False))
        self.clock(128, 100)
        self.payer, self.owner, self.mint = actor("founder"), address("founder"), address("mint")
        self.k = k = r.derive(PROGRAM, self.mint)
        self.calls = []
        self.guarded = False
        self.funding = dict(founder=4_000_000_000, participant1=250_000_000, participant2=350_000_000,
                            operator=50_000_000, alternate=50_000_000, donor=10_000_000)
        for label, amount in self.funding.items():
            self.vm.airdrop(address(label), amount)
        need(str(k["reserve"]) == "33S4fefxDJ9Bz6KmHns37uvwcWSPQnsEyopAZ6YtJpdo", "D33")
        need(snapshot["genesis"] == "EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG", "Devnet fixture")
        accounts = snapshot["accounts"]
        for program, digest in IMAGES.items():
            image = b64decode(accounts[str(pda(LOADER, program))]["data"][0])[45:]
            need(sha256(image).hexdigest() == digest, f"unexpected program {program}")
            self.vm.add_program(program, image)
        config = b64decode(accounts[str(k["config"])]["data"][0])
        need(sha256(config).hexdigest() == "3b5ca2f3187261cc048e2353789242067c3aff19cab67168f86dbbd29d99f21c",
             "unsupported starting configuration")
        rent = self.vm.minimum_balance_for_rent_exemption
        self.vm.set_account(k["config"], Account(rent(len(config)), config, CP))
        self.edit(k["config"], 108, pack("<Q", 500))
        self.vm.set_account(WSOL, Account(rent(82), bytes(r.Mint(None, 0, 9, True, None)), LEGACY))
        native = r.TokenAccount(WSOL, address("receiver"), 0, None, r.TokenAccountState.Initialized,
                                rent(165), 0, None)
        self.vm.set_account(RECEIVER, Account(rent(165), bytes(native), LEGACY))
        # Stage a synthetic upgrade authority on a private loader account, then remove it via the loader.
        self.vm.add_program_with_loader(PROGRAM, elf, LOADER)
        need(self.data(PROGRAM) == pack("<I", 2) + bytes(k["program_data"]), "ProgramData")
        self.edit(k["program_data"], 0, pack("<IQB", 3, 0, 1) + bytes(self.owner))
        need(self.data(k["program_data"])[45:] == elf, "ELF mismatch")
        self.reserve, self.record = k["reserve"], k["htfp-reserve-storage"]
        self.cfg, self.inv, self.vol = k["htfp-config"], k["htfp-inventory"], k["htfp-volume"]
        self.tax, self.custody = k["htfp-tax-authority"], k["htfp-tax-custody"]
        self.pool, self.h, self.w = k["pool"], k["vault1"], k["vault0"]

    def edit(self, account, start, replacement):
        old = self.vm.get_account(account)
        raw = old.data[:start] + replacement + old.data[start+len(replacement):]
        self.vm.set_account(account, Account(old.lamports, raw, old.owner, old.executable, old.rent_epoch))

    def amount(self, account, offset=64):
        return u64(self.data(account), offset)

    def send(self, label, instructions, extra=(), refusal=None, payer="founder"):
        sender = actor(payer)
        fee_payer = sender.pubkey()
        guard = [htfp(6)] if self.guarded else []
        budget = set_compute_unit_limit(1_200_000 + len(self.calls))
        tx = Transaction.new_signed_with_payer([budget, *guard, *instructions], fee_payer,
                                               [sender, *extra], self.vm.latest_blockhash())
        tx.verify()
        need(len(bytes(tx)) <= 1232, "message too large")
        watched = {a.pubkey for op in instructions for a in op.accounts if a.is_writable and a.pubkey != fee_payer}
        before = {k: self.vm.get_account(k) for k in watched}
        balance = self.vm.get_balance(fee_payer)
        result = self.vm.send_transaction(tx)
        if refusal:
            need(hasattr(result, "err") and refusal in str(result.err()), (label, str(result)))
            need(all(self.vm.get_account(k) == v for k, v in before.items()), f"rollback {label}")
            need(balance - self.vm.get_balance(fee_payer) == 5000 * len(tx.signatures), "failure debit")
        else:
            need(not hasattr(result, "err"), (label, str(result)))
        meta = result.meta() if refusal else result
        receipt = dict(action=label, slot=self.vm.get_clock().slot, modeled_fee=5000 * len(tx.signatures),
                       cu=meta.compute_units_consumed(), payer=payer, bytes=len(bytes(tx)))
        self.events = {}
        for line in meta.logs():
            if line.startswith("Program data: "):
                event = b64decode(line[14:])
                if event.startswith(b"HTFPEVT1\1"):
                    self.events[event[9]] = event
        if refusal:
            origin = next(line.split()[1] for line in meta.logs() if line.startswith("Program ") and " failed:" in line)
            expected = {"Immutable": LOADER, "Custom(32)": TOKEN, "Custom(5)": TOKEN,
                        "Custom(6000)": CP, "Custom(6006)": CP}.get(refusal, PROGRAM)
            need(origin == str(expected), "unexpected error origin")
            receipt.update(refusal=refusal, origin=origin, rollback=True)
        self.calls.append(receipt)
        return tx

    def issue_and_seal(self):
        p, m = self.owner, self.mint
        self.guarded = True
        lamports = self.vm.minimum_balance_for_rent_exemption(414 + len(METADATA))
        auth = bytes(p)
        init = discriminator("spl_token_metadata_interface:initialize_account")
        self.send("create zero-rate mint", [
            create_account(dict(from_pubkey=p, to_pubkey=m, owner=TOKEN, lamports=lamports, space=346)),
            ix(TOKEN, bytes([26, 0, 1]) + auth + b"\1" + bytes(self.tax) + pack("<HQ", 0, MAX), [m], [m]),
            ix(TOKEN, bytes([39, 0]) + auth + bytes(m), [m], [m]),
            ix(TOKEN, bytes([20, 7]) + auth + b"\1" + auth, [m], [m]),
            ix(TOKEN, init + METADATA[:-4], [m, p, m, p], [m], [p]),
        ], [actor("mint")])
        self.holding = self.associated(p, m, TOKEN)
        mint_to = ix(TOKEN, pack("<BQB", 14, SUPPLY, 7), [m, self.holding, p], [m, self.holding], [p])
        self.send("mint full supply once", [mint_to])
        raw = self.data(m)
        fee, pointer, metadata = r.mint_fields(raw)
        need(raw[:36] == raw[46:82] == pack("<I", 1) + auth, "mint and freeze authorities")
        need(metadata == auth + bytes(m) + METADATA and pointer == metadata[:64], "initial metadata")
        need(fee[:64] == auth + bytes(self.tax) and bps(raw, 4) == 0, "initial tax authorities")
        need(self.amount(m, 36) == self.amount(self.holding) == SUPPLY, "one trillion HTFP")
        revoke = discriminator("spl_token_metadata_interface:update_the_authority") + bytes(32)
        self.schedule_tx = self.send("schedule and seal", [
            ix(TOKEN, bytes([26, 5]) + pack("<HQ", 800, MAX), [m, p], [m], [p]),
            *(ix(TOKEN, bytes([6, kind, 0]), [m, p], [m], [p]) for kind in (0, 1, 4, 12)),
            ix(TOKEN, revoke, [m, p], [m], [p]),
        ])
        self.schedule_slot = self.vm.get_clock().slot
        epoch = self.vm.get_epoch_schedule().get_epoch(self.schedule_slot)
        raw = self.data(m)
        fee, pointer, metadata = r.mint_fields(raw)
        need(raw[:4] == raw[46:50] == bytes(4), "mint and freeze sealed")
        need(fee[:64] == bytes(32) + bytes(self.tax), "withdrawal restricted")
        need(metadata == bytes(32) + bytes(m) + METADATA and pointer == metadata[:64], "metadata sealed")
        need(r.fee_schedule(raw) == [(epoch, MAX, 0), (epoch+2, MAX, 800)], "epoch schedule")
        self.send("repeat mint", [mint_to], refusal="Custom(5)")
        need(self.data(m) == raw, "issuance cannot recur")

    def initialize(self):
        p = self.owner
        setup = [self.cfg, self.inv, self.mint, self.custody, self.tax, self.reserve,
                 self.holding, p, TOKEN, SYSTEM, self.record]
        initialize = htfp(0, setup, [setup[i] for i in (0, 1, 3, 5, 7, 10)], [p])
        original = self.vm.get_account(self.mint)
        self.edit(self.mint, len(original.data)-5, b"X")
        self.send("different metadata URI", [initialize], refusal="Custom(7016)")
        self.vm.set_account(self.mint, original)
        self.send("initialize HTFP", [initialize])
        self.technical = self.amount(self.record, 9)
        need(self.technical == self.vm.minimum_balance_for_rent_exemption(0) ==
             self.vm.get_balance(self.reserve), "technical basis")
        need(self.amount(self.custody) == self.amount(self.inv, 12) == 0, "empty inventory")
        pd = self.k["program_data"]
        seal = ix(LOADER, pack("<I", 4), [pd, p], [pd], [p])
        self.send("remove local upgrade power", [seal])
        need(self.data(pd)[12] == 0, "upgrade power")
        self.send("immutable program", [seal], refusal="Immutable")

    def allocate(self, bindings):
        dossier = r.opening_bound(self, self.k, dossier=True)
        # Bind this synthetic tower and schedule to the genesis of the archived dependency fixture.
        dossier["genesis_hash"] = bindings["inputs"]["genesis"]
        self.bound = release.verify_opening(dossier, bindings)
        self.bound.pop("dossier_sha256")  # Includes the disposable transaction signature.
        self.opening = int(self.bound["minimum_open_time_s"])
        self.people = [self.associated(address(label), self.mint, TOKEN)
                       for label in ("participant1", "participant2", "team", "marketing")]
        raised = [200_000_000, 300_000_000]
        people = [actor("participant1"), actor("participant2")]
        pool_sol = sum(raised)*80//100
        self.send("synthetic contributions", [sol(k.pubkey(), self.owner, n)
                  for k, n in zip(people, raised, strict=True)], people)
        self.send("back reserve", [sol(self.owner, self.reserve, sum(raised) - pool_sol)])
        awards = [SUPPLY*55*n//(100*sum(raised)) for n in raised] + [SUPPLY//20]*2
        # The last 13 raw marketing units are a nonzero checked fee witness in the pool packet.
        self.send("zero-fee distribution", [self.zero_transfer(who, n - (13 if i == 3 else 0))
                  for i, (who, n) in enumerate(zip(self.people, awards, strict=True))])
        market = r.fund_cpmm(self, self.k, self.people[-1], self.opening, pool_sol, SUPPLY*35//100)
        self.lp = market["received_lp"]
        self.wrapped = ata(self.owner, WSOL, LEGACY)
        need([self.amount(x) for x in self.people] == awards and self.amount(self.holding) == 0, "distribution")
        need(all(self.amount(x, -8) == 0 for x in self.people), "no distribution withholding")
        need(self.vm.get_balance(self.reserve) == self.technical + 100_000_000, "backing")
        return dict(contributions=raised, awards=awards, pool_htfp=self.amount(self.h), pool_wsol=pool_sol,
                    distributor=0, backing=100_000_000, technical=self.technical, **market)

    def initialize_pool(self, witness, create):
        k, p = self.k, self.owner
        setup = [self.cfg, self.inv, self.vol, p, SYSTEM, CP, k["config"], self.pool,
                 k["observation"], self.h, self.w]
        admission = htfp(4, setup, [self.inv, self.vol, p], [p])
        # Admission sees the exact launch balances. Any mismatch rolls back the
        # marketing witness, pool creation, initial deposits and LP issuance.
        packet = [witness, create, admission]
        for offset, wrong, valid in [(108, 2500, 500), (12, 2499, 2500)]:
            self.edit(k["config"], offset, pack("<Q", wrong))
            self.send(f"reject launch rate at {offset}", packet, refusal="Custom(7025)")
            self.edit(k["config"], offset, pack("<Q", valid))
        data = create.data
        for label, variant in [
            ("single-token mode", data[:-1] + bytes([1])),
            ("early opening", data[:24] + pack("<Q", self.opening - 1) + data[32:]),
        ]:
            wrong_create = Instruction(create.program_id, variant, create.accounts)
            self.send(f"reject {label}", [witness, wrong_create, admission], refusal="Custom(7025)")
        self.send("fund and admit 2500/500 launch", packet)
        need(self.data(self.vol)[:10] == b"HTFPVOL2\x02\0" and not any(self.data(self.vol)[43:]), "idle")

    def lock_before_open(self):
        self.clock(131, 103)
        k, p, n = self.k, self.owner, address("fee-key")
        authority = pda(LOCKER, b"lock_cp_authority_seed")
        self.escrow = ata(authority, k["lp"], LEGACY)
        self.position = pda(LOCKER, b"locked_liquidity", n)
        self.fee_ata = ata(p, n, LEGACY)
        self.owner_lp = ata(p, k["lp"], LEGACY)
        metadata = pda(META, b"metadata", META, n)
        keys = [authority, p, p, p, n, self.fee_ata, self.pool, self.position, k["lp"], self.owner_lp,
                self.escrow, self.w, self.h, metadata, RENT, SYSTEM, LEGACY, ATA, META]
        clock = self.vm.get_clock()
        need(clock.unix_timestamp < self.amount(self.pool, 373) and bps(self.data(self.mint), clock.epoch) == 0,
             "missed lock window")
        frozen = {a: self.data(a) for a in [self.pool, self.w, self.h, k["lp"]]}
        packet = ix(LOCKER, bytes.fromhex("d89d1d4e26331f1a") + pack("<Q?", self.lp, False),
                    keys, [keys[i] for i in (1, 4, 5, 7, 9, 10, 11, 12, 13)], [p, n])
        self.send("lock entire LP before opening", [packet], [actor("fee-key")])
        need(all(self.data(a) == old for a, old in frozen.items()), "lock moved underlying assets")
        need(self.data(self.escrow)[:64] == bytes(k["lp"]) + bytes(authority), "escrow authority")
        need(self.amount(self.escrow) == self.lp and self.amount(self.owner_lp) == 0, "LP escrow")
        mint = self.data(n)
        need(mint[:4] == mint[46:50] == bytes(4) and mint[44:46] == bytes([0, 1])
             and u64(mint, 36) == self.amount(self.fee_ata) == 1, "sole Fee Key")
        need(self.data(self.fee_ata)[:64] == bytes(n) + bytes(p), "Fee Key holder")
        pos = self.data(self.position)
        need(self.vm.get_account(self.position).owner == LOCKER and
             pos[64:192] == b"".join(map(bytes, [self.pool, n, p, k["lp"]])) and
             unpack_from("<QQ", pos, 8) == (self.lp, 0), "position")
        self.guarded = False
        return dict(second=clock.unix_timestamp, opening=self.opening, fee_mint=str(n), owner=str(p),
                    supply=1, escrow=str(self.escrow), escrow_owner=str(authority),
                    position=str(self.position), owner_lp=0, locked=self.lp)

    def effective(self, vault):
        side = 8 if vault == self.h else 0
        return self.amount(vault) - sum(self.amount(self.pool, i + side) for i in (341, 357, 397))

    def trade(self, buy):
        k, p = self.k, self.owner
        amount = 100_000 if buy else 100_000_000_000_000
        def order(a, b):
            return [a, b] if buy else [b, a]
        src, dst = order(self.wrapped, self.holding)
        first, second = order(self.w, self.h)
        x, y = self.effective(first), self.effective(second)
        received = amount if buy else amount - withholding(amount)
        curve = received - (received*3000 + 999999)//1_000_000
        gross = curve*y//(x + curve)
        out = gross - withholding(gross) if buy else gross
        args = [p, k["authority"], k["config"], self.pool, src, dst, first, second,
                *order(LEGACY, TOKEN), *order(WSOL, self.mint), k["observation"]]
        swap = ix(CP, discriminator("global:swap_base_input") + pack("<QQ", amount, out),
                  args, [self.pool, src, dst, first, second, k["observation"]], [p])
        if buy:
            self.send("wrap local trade input", [sol(p, src, amount), ix(LEGACY, bytes([17]), [src], [src])])
            for slot, time, fee in ((191, 125, 0), (192, 126, 800)):
                self.clock(slot, time)
                need(bps(self.data(self.mint), self.vm.get_clock().epoch) == fee, "rate boundary")
                self.send(f"early swap at {fee} bps", [swap], refusal="Custom(6000)")
            # A missed-window guard aborts the whole packet, including its earlier payment.
            self.send("stale funding", [sol(p, self.reserve, 1000), htfp(6)], refusal="Custom(7016)")
            sender, dst_ata = self.people[:2]
            stale = ix(TOKEN, pack("<BBQBQ", 26, 1, 13, 7, 0), [sender, self.mint, dst_ata, address("participant1")],
                       [sender, dst_ata], [address("participant1")])
            self.send("stale zero-fee transfer", [stale], refusal="Custom(32)", payer="participant1")
            self.clock(self.schedule_slot + (self.opening - 100)*5//2, self.opening)
        else:
            self.clock(self.vm.get_clock().slot + 3, self.opening + 1)
        need(bps(self.data(self.mint), self.vm.get_clock().epoch) == 800, "active before swap")
        before = [self.amount(k) for k in (src, dst, first, second)]
        self.send("buy" if buy else "sell", [swap])
        need([self.amount(k) - old for k, old in zip((src, dst, first, second), before, strict=True)] ==
             [-amount, out, received, -gross] and out > 0, "trade balance reconciliation")
        tax = withholding(gross if buy else amount)
        need(self.amount(dst if buy else first, -8) == tax, "trade tax")
        return dict(input=amount, output=out, withheld=tax, second=self.vm.get_clock().unix_timestamp)

    def claim(self, lp):
        k, p, w, h = self.k, self.owner, self.w, self.h
        wallets = [self.wrapped, self.holding]
        before = [self.amount(a) for a in wallets + [w, h]]
        tax = self.amount(self.holding, -8)
        prior = [self.effective(a) for a in (w, h)]
        owner_key = self.data(self.fee_ata)
        if lp:
            accounts = [pda(LOCKER, b"lock_cp_authority_seed"), p, self.fee_ata, self.position,
                        CP, k["authority"], self.pool, k["lp"], *wallets, w, h, WSOL, self.mint,
                        self.escrow, LEGACY, TOKEN, MEMO]
            pool_lp = self.amount(self.pool, 333)
            request = ix(LOCKER, bytes.fromhex("081e33c7d1b8f785") + pack("<Q", self.lp), accounts,
                         [accounts[i] for i in (2, 3, 6, 7, 8, 9, 10, 11, 14)], [p])
            self.send("collect fees through Fee Key", [request])
            remaining, collected = unpack_from("<QQ", self.data(self.position), 8)
            need(remaining + collected == self.lp and 0 < collected < self.lp, "fee counters")
            need(remaining == self.amount(self.escrow) == self.amount(k["lp"], 36) ==
                 self.amount(self.pool, 333)-100 and self.amount(self.owner_lp) == 0, "LP custody")
            expected = [n*collected//pool_lp for n in prior]
        else:
            share = pda(CP, b"creator_fee_share", p, k["config"])
            need(not self.vm.get_account(share) and not self.amount(k["config"], 116), "creator split")
            expected = [self.amount(self.pool, offset) for offset in (397, 405)]
            keys = [p, k["authority"], self.pool, k["config"], w, h, WSOL, self.mint, *wallets,
                    LEGACY, TOKEN, ATA, SYSTEM, share]
            request = ix(CP, discriminator("global:collect_creator_fee"), keys, [p, self.pool, w, h, *wallets], [p])
            self.send("collect creator fees", [request])
            need([self.effective(a) for a in (w, h)] == prior and not any(self.data(self.pool)[397:413]),
                 "creator liabilities")
        wsol, gross = expected
        fee = withholding(gross)
        need(min(wsol, gross-fee) > 0 and self.data(self.fee_ata) == owner_key, "claim and key")
        need([self.amount(a) - old for a, old in zip(wallets + [w, h], before, strict=True)] ==
             [wsol, gross-fee, -wsol, -gross] and self.amount(self.holding, -8)-tax == fee, "claim delta")
        result = dict(wsol=wsol, gross_htfp=gross, withheld=fee, net_htfp=gross-fee)
        if lp:
            result.update(lp_collected=collected, lp_remaining=remaining)
        return result

    def recover(self):
        src, dst = self.people[:2]
        n, user = 10**18, address("participant1")
        transfer_ix = ix(TOKEN, pack("<BQB", 12, n, 7), [src, self.mint, dst, user], [src, dst], [user])
        old = self.amount(dst)
        self.send("ordinary taxed transfer", [transfer_ix], payer="participant1")
        need(self.amount(dst)-old == n-withholding(n) and self.amount(dst, -8) == withholding(n), "transfer")
        inputs = [self.holding, self.h, dst]
        base = [self.cfg, self.inv, self.mint, self.custody, self.tax, TOKEN]
        sources = [self.amount(k, -8) for k in inputs]
        booked = sum(sources)
        spendable = [self.amount(k) for k in inputs]
        op = htfp(1, base + inputs, base[1:4] + inputs, payload=pack("<H", len(inputs)))
        self.edit(self.pool, 329, b"\4")
        self.send("recover with paused market", [op], payer="operator")
        need(unpack_from("<QQQH", self.events[1], 74) == (booked, 0, booked, len(inputs)), "Recover event")
        need(self.amount(self.inv, 12) == self.amount(self.custody) == booked, "booking")
        need(spendable == [self.amount(k) for k in inputs] and not any(self.amount(k, -8) for k in inputs),
             "harvest changed unrelated balances")
        return dict(transfer_gross=n, source_withholding=sources, booked=booked)

    def packet(self, payer, quantity):
        seq = self.amount(self.vol, 59)
        temp = pda(PROGRAM, b"htfp-tmp-wsol", self.mint, pack("<Q", seq))
        k = self.k
        keys = [self.cfg, self.inv, self.vol, self.mint, self.custody, self.tax, self.reserve, temp,
                k["htfp-settle-auth"], address(payer), TOKEN, LEGACY, WSOL, SYSTEM, SYSVAR, CP,
                k["config"], k["authority"], self.pool, self.h, self.w, k["observation"]]
        writes = [keys[i] for i in (1, 2, 3, 4, 6, 7, 9, 18, 19, 20, 21)]
        return [htfp(3, keys, writes, [keys[9]], pack("<Q", quantity)),
                htfp(5, keys[:3] + [SYSVAR], keys[1:3], payload=pack("<Q", seq+1))]

    def rates(self, trade, creator, protocol, fund):
        self.edit(self.k["config"], 12, pack("<QQQ", trade, protocol, fund))
        self.edit(self.k["config"], 108, pack("<Q", creator))

    def quote(self, q):
        x, y = self.effective(self.h), self.effective(self.w)
        t, c, p, f = [self.amount(self.k["config"], off) for off in (12, 108, 20, 28)]
        gross = 5*(q//8)
        net = gross - withholding(gross)
        fees = (net*(t+c) + 999999)//1_000_000
        creator = fees*c//(t+c) if t+c else 0
        protocol, fund = [(fees-creator)*n//1_000_000 for n in (p, f)]
        out = (net-fees)*y//(x + net-fees)
        return dict(x=x, y=y, cap=x//100, ppm=[t, c, p, f], quantity=q, gross=gross, burn=q-gross,
                    withheld=gross-net, added=[0, protocol, 0, fund, 0, creator], credit=out)

    def settle(self, label, q, payer):
        quote = self.quote(q)
        need(0 < quote["gross"] <= quote["cap"] and quote["credit"] > 0, "positive capped lot")
        ops = self.packet(payer, q)
        temp = ops[0].accounts[7].pubkey
        def state():
            return dict(seq=self.amount(self.vol, 59), inventory=self.amount(self.inv, 12),
                        supply=self.amount(self.mint, 36), reserve=self.vm.get_balance(self.reserve),
                        h=self.amount(self.h), tax=self.amount(self.h, -8), w=self.amount(self.w),
                        liabilities=[self.amount(self.pool, i) for i in (341, 349, 357, 365, 397, 405)])
        before = state()
        account = address(payer)
        original = self.vm.get_balance(account)
        self.send(label, ops, payer=payer)
        after = state()
        expected = dict(seq=1, inventory=-q, supply=-quote["burn"], reserve=quote["credit"],
                        h=quote["gross"]-quote["withheld"], tax=quote["withheld"], w=-quote["credit"])
        need(all(after[k]-before[k] == delta for k, delta in expected.items()), label)
        need([a-b for a, b in zip(after["liabilities"], before["liabilities"], strict=True)] ==
             quote["added"], "liability changes")
        need(self.amount(self.custody) == after["inventory"] and not any(self.data(self.vol)[67:]) and
             self.data(self.inv)[11] == 0, "custody and idle sequence")
        need(not self.vm.get_account(temp) and original - self.vm.get_balance(account) == 5000,
             "temporary account and rent refund")
        event, nonce = self.events[3], after["seq"]
        rent = self.vm.minimum_balance_for_rent_exemption(165)
        need(unpack_from("<14Q", event, 202) ==
             (before["seq"], nonce, q, quote["burn"], quote["gross"], quote["withheld"],
              quote["gross"]-quote["withheld"], quote["x"], quote["credit"], 0, rent, rent,
              before["inventory"], after["inventory"]), "atomic settlement event")
        need(u64(event, 354) == nonce and unpack_from("<QQ", self.events[5], 74) == (nonce, nonce),
             "Finalize nonce and sequence")
        return dict(name=label, payer=payer, before=before, quote=quote, after=after,
                    advance_refunded=rent, operator_fee=5000, idle=True)

    def exercise(self):
        limit = self.effective(self.h)//100//5*8
        need(self.amount(self.inv, 12) >= limit+8, "coverage above D48")
        payer = "alternate"
        first, last = self.packet(payer, limit)
        def refused(label, code, packet=None):
            self.send(label, packet or [first, last], refusal=f"Custom({code})", payer=payer)
        refused("paused", 7025)
        self.edit(self.pool, 329, bytes(1))
        refused("over D48", 7020, self.packet(payer, limit+8))
        refused("zero proceeds after rounding", 7008, self.packet(payer, 8))
        saved = self.vm.get_account(self.pool)
        self.vm.set_account(self.pool, Account(0, b"", SYSTEM))
        refused("missing pool", 7025)
        self.vm.set_account(self.pool, saved)
        self.edit(self.pool, 40, bytes(address("alternate")))
        refused("different creator", 7025)
        self.vm.set_account(self.pool, saved)
        self.rates(0, 0, 120000, 40000)
        refused("captured CPMM refuses both zero", 6006)
        self.rates(2500, 500, 120000, 40000)
        refused("late second Process", 7006, [first, self.packet(payer, 0)[0], last])
        need(3 in self.events and 5 not in self.events, "expected successful first CPI before rollback")
        settlements = [self.settle("retry at D48", limit, payer)]
        refused("no duplicate settlement", 7006)
        # Reuse the same image, pool, inventory and clock across all changes.
        # Creation policy, collector addresses and collection share do not price a sale.
        config = self.k["config"]
        self.edit(config, 9, bytes([1]))
        self.edit(config, 36, pack("<Q", 200_000_000) + bytes(address("fees")) + bytes(address("fund")))
        self.edit(config, 116, pack("<Q", 300_000))
        q = self.amount(self.inv, 12)//(4*8)*8
        for label, rates in [("creator only", (0, 500, 120000, 40000)),
                             ("trade only", (3000, 0, 120000, 40000)),
                             ("reallocated shares", (1000, 2000, 200000, 90000)),
                             ("synthetic 95 percent", (949500, 500, 100000, 80000))]:
            prior = self.quote(q)
            self.rates(*rates)
            trade = self.settle(label, q, "operator")
            if label == "reallocated shares":
                need(prior["credit"] == trade["quote"]["credit"] and
                     prior["added"] != trade["quote"]["added"], "same quote, changed fee liabilities")
            trade["previous_estimate"] = prior["credit"]
            settlements.append(trade)
        need(settlements[-1]["previous_estimate"] > settlements[-1]["quote"]["credit"], "stale quote")
        return settlements

    def redeem(self):
        self.edit(self.pool, 329, b"\4")
        amount, donor = 10**17, address("donor")
        supply = self.amount(self.mint, 36)
        before = self.vm.get_balance(self.reserve)
        need(self.amount(self.record, 9) == self.technical, "technical basis")
        initial = (before-self.technical)*amount//supply
        external = self.vm.get_balance(donor)
        self.send("synthetic 3510 transfer", [sol(donor, self.reserve, 3510)], payer="donor")
        after = self.vm.get_balance(self.reserve)
        need(after-before == 3510 and self.amount(self.record, 9) == self.technical and
             self.amount(self.mint, 36) == supply and external-self.vm.get_balance(donor) == 8510,
             "ordinary reserve transfer")
        due = (after-self.technical)*amount//supply
        need(due > initial, "expected higher backing")
        recipient, source = address("participant2"), self.people[0]
        signer = address("participant1")
        keys = [self.cfg, self.inv, self.mint, source, self.reserve, recipient, signer, TOKEN, SYSTEM, self.record]
        bal, owned = self.vm.get_balance(recipient), self.amount(source)
        for excess in (1, 0):
            payload = pack("<QQ", amount, due+excess) + bytes(recipient) + bytes(2)
            op = htfp(2, keys, keys[1:6], [signer], payload)
            self.send("excessive redemption minimum" if excess else "holder redemption",
                      [op], refusal="Custom(7009)" if excess else None, payer="participant1")
        need(self.vm.get_balance(recipient)-bal == after-self.vm.get_balance(self.reserve) == due and
             supply-self.amount(self.mint, 36) == owned-self.amount(source) == amount and
             self.amount(self.record, 9) == self.technical, "redemption reconciliation")
        need(unpack_from("<7Q", self.events[2], 138) ==
             (amount, due, supply, after-self.technical, self.technical, due, supply-amount), "Redeem event")
        return dict(source="Synthetic PIV1-sized payment by an unrelated local actor", payment=3510,
                    technical=self.technical, pre_burn_supply=supply, before=before, funded=after,
                    burn=amount, prior_quote=initial, payout=due, end=self.vm.get_balance(self.reserve))


def run(snapshot, elf, bindings):
    _, expected = release.generate(release.LOCAL.read_bytes())
    need(bindings == expected, "expected synthetic binding report")
    doc = bindings["inputs"]
    need(str(snapshot["contextSlot"]) == doc["capture_slot"], "capture slot")
    with patch.multiple(r, CPMM=CP, FEE_RECEIVER=RECEIVER):
        b = ReleaseBank(snapshot, elf)
        need(sha256(b.data(ATA)).hexdigest() == doc["ata_sha256"], "ATA image")
        need(b.data(b.k["config"]).hex() == doc["config_hex"], "initial configuration")
        b.issue_and_seal()
        mint_data = b.data(b.mint)
        need(sha256(r.mint_fields(mint_data)[2]).hexdigest() == bindings["inline_metadata_sha256"],
             "metadata hash")
        b.initialize()
        allocation = b.allocate(bindings)
        lock = b.lock_before_open()
        need(str(b.opening) == doc["open_time"] and str(b.position) == bindings["roles"]["POSITION"] and
             str(b.escrow) == bindings["roles"]["ESCROW"], "opening and lock bindings")
        reserve = b.vm.get_balance(b.reserve)
        buy, sale = b.trade(True), b.trade(False)
        creator, fees = b.claim(False), b.claim(True)
        need(b.vm.get_balance(b.reserve) == reserve, "founder claims changed backing")
        frozen = {a: b.data(a) for a in (b.escrow, b.position, b.fee_ata, b.k["lp"], address("fee-key"))}
        recovery = b.recover()
        settlements = b.exercise()
        redemption = b.redeem()
        need(all(b.data(a) == data for a, data in frozen.items()), "position changed")
        need(b.vm.get_balance(b.reserve) == b.technical + 100_000_000 +
             sum(t["quote"]["credit"] for t in settlements) + 3510 - redemption["payout"],
             "reserve reconciliation")
        need(b.data(b.k["program_data"])[45:] == elf and b.data(b.k["program_data"])[12] == 0, "immutable ELF")
        last = b.data(b.mint)
        need(last[:36]+last[44:] == mint_data[:36]+mint_data[44:], "mint changes beyond supply")
        commitment, market = b.data(b.cfg)[-32:].hex(), b.data(b.vol)[11:43].hex()
        need((commitment, market) == (bindings["commitment"], bindings["processing_commitment"]), "bindings")
        return dict(scope="SYNTHETIC_OFFLINE_ONLY", slot=snapshot["contextSlot"], elf=sha256(elf).hexdigest(),
                    commitment=commitment, market=market, allocations=allocation, schedule=r.fee_schedule(b.data(b.mint)),
                    initial_lamports=b.funding, program=str(PROGRAM), reserve=str(b.reserve), mint=str(b.mint),
                    pool=str(b.pool), metadata=doc["metadata"], opening=b.bound, lock=lock,
                    authorities=dict(mint=None, freeze=None, metadata=None, pointer=None, fee_config=None,
                                     program_upgrade=None, withdraw_withheld=str(b.tax)),
                    buy=buy, sale=sale, creator=creator, lp_fees=fees, recover=recovery, settlements=settlements,
                    redemption=redemption, calls=b.calls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("snapshot", "elf", "bindings"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    image = r.pinned(args.elf, args.sha256)
    print(json.dumps(run(json.loads(args.snapshot.read_bytes()), image,
                         json.loads(args.bindings.read_bytes())), indent=2))
