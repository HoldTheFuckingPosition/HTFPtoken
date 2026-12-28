"""Offline-only unsigned Loader V3 and CPMM rehearsal on one frozen Devnet bank."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack_from
import sys

from agave import Agave
from solders import solders
from solders.account import Account
from solders.clock import Clock
from solders.compute_budget import set_compute_unit_limit
from solders.instruction import AccountMeta, Instruction
from solders.litesvm import LiteSVM
from solders.message import Message
from solders.pubkey import Pubkey
from solders.rent import Rent
from solders.signature import Signature
from solders.system_program import create_account_with_seed, transfer
from solders.transaction import Transaction

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "production_volume"))
from test_local_process import ROLES, WRITABLE

CAPTURE = "fa2353d31ccbb636c12b5abaa031debd03c61076101609a2482b1c5e8151ebad"
BASELINE = "924ca1e2c7a6921c751a6549bf66bc1f2da76d88ea633b351fef480a160e7898"
COMMITMENT = bytes.fromhex("581b50b271ca5aba3febc35c4906d1ba4181b855375c3c35a4f0ec77157c3168")
EXTRA = {
    "funder": "4WKQg3Sm8bvHS8DBmxoiMMi4Fev4mJU6ZLwGSTg6jDna",
    "p1": "9ViHgLcWjiJy7mMvKqjMUg1vNLKhfszPFLXxxhwQbfpn",
    "p2": "FU4g1CS4JoXHuAf4oap7YmJHYj3S59aM2UeeJWbTEYvU",
    "lp": "5Lym9785jrkm4vd4wJT7ZguKXDNr7TntP5FtxeVp6CvP",
    "wrap": "J56rRhyaeq6JQZoFmakdYg9SdhhnYWYmej6d5bDi7rck",
    "loader": "BPFLoaderUpgradeab1e11111111111111111111111",
    "clock": "SysvarC1ock11111111111111111111111111111111",
    "rent": "SysvarRent111111111111111111111111111111111",
}
PREFIX = b'HTFP\x01'
SWAP = sha256(b"global:swap_base_input").digest()[:8]
PK = Pubkey.from_string


def digest(b):
    return sha256(b).hexdigest()


def u64(data, at=64):
    return unpack_from("<Q", data, at)[0]


def changed(data, at, n):
    return data[:at] + pack("<Q", n) + data[at+8:]


def raw(row):
    return b64decode(row["data"][0], validate=True)


def quote(gross, x, y, sell=True):
    tax = (gross * 8 + 99) // 100 if sell else 0
    net = gross - tax
    fees = (net + 199) // 200
    trade, creator = fees - fees // 2, fees // 2
    output = (net - fees) * y // (x + net - fees)
    return dict(gross=gross, input_tax=tax, net=net, output=output,
                protocol=trade * 12 // 100, fund=trade * 4 // 100, creator=creator,
                output_tax=0 if sell else (output * 8 + 99) // 100)


class Bank:
    def __init__(self, snapshot):
        k = self.k = {n.lower(): PK(a) for n, a in {**snapshot["roles"], **EXTRA}.items()}
        k["payer"] = k["participant-one"]
        rows = snapshot["accounts"]
        vm = self.vm = LiteSVM().with_sigverify(False).with_transaction_history(0).with_log_bytes_limit(None)
        vm.set_clock(Clock.from_bytes(raw(rows[EXTRA["clock"]])))
        vm.set_rent(Rent.from_bytes(raw(rows[EXTRA["rent"]])))
        assert vm.get_clock().slot == snapshot["contextSlot"]
        self.journal = []
        self.messages = []

        def load(key):
            row = rows[str(key)]
            if row:
                account = Account(row["lamports"], raw(row), PK(row["owner"]), row["executable"], row["rentEpoch"])
                vm.set_account(key, account)
                assert vm.get_account(key) == account

        for name in ("program", "amm", "token2022", "legacy_token"):
            key = k[name]
            pointer = raw(rows[str(key)])
            assert pointer[:4] == pack("<I", 2)
            load(Pubkey.from_bytes(pointer[4:]))
            load(key)
        for key in set(k.values()):
            if str(key) in rows and rows[str(key)] and not rows[str(key)]["executable"]:
                if key not in (k["clock"], k["rent"]):
                    load(key)
        assert digest(self.data("program_data")[45:]) == BASELINE
        assert self.data("volume")[11:43] == COMMITMENT
        assert self.data("program_data")[12:45] == b"\x01" + bytes(k["deployment-payer"])

    def account(self, name):
        return self.vm.get_account(self.k[name])

    def data(self, name):
        return self.account(name).data

    def balance(self, name):
        return self.vm.get_balance(self.k[name]) or 0

    def ix(self, name, data, roles, writable=(), signers=()):
        if isinstance(roles, str):
            roles = roles.split()
        return Instruction(self.k[name], data, [AccountMeta(self.k[n], n in signers, n in writable) for n in roles])

    def execute(self, label, ops, error=None, payer="payer", budget=600_000):
        if budget:
            ops = [set_compute_unit_limit(budget), *ops]
        msg = Message.new_with_blockhash(ops, self.k[payer], self.vm.latest_blockhash())
        count = msg.header.num_required_signatures
        tx = Transaction.populate(msg, [Signature.default()] * count)
        assert len(bytes(tx)) <= 1232, (label, len(bytes(tx)))
        if error is not None:
            before = {key: self.vm.get_account(key) for key in msg.account_keys}
        if isinstance(self.vm, Agave):
            failure, cu, logs = self.vm.run(tx)
        else:
            result = self.vm.send_transaction(tx)
            failure = str(result.err()) if hasattr(result, "err") else None
            meta = result.meta() if failure else result
            cu, logs = meta.compute_units_consumed(), meta.logs()
        assert bool(failure) == (error is not None), (label, failure, logs)
        fee = count * 5000
        if failure:
            assert error in failure, (label, failure, logs)
            for key, old in before.items():
                now = self.vm.get_account(key)
                if key == self.k[payer]:
                    assert now == Account(old.lamports - fee, old.data, old.owner, old.executable, old.rent_epoch)
                else:
                    assert now == old, (label, key)
        if not failure:
            self.messages.append((label, msg))
        self.journal.append(dict(action=label, packet=len(bytes(tx)), cu=cu,
                                 fee=fee, error=failure))
        return logs

    def upgrade(self, elf, runner=None):
        k = self.k
        pd = self.data("program_data")
        capacity = len(pd) - 45
        assert len(elf) <= capacity and digest(elf) != BASELINE
        seed = "htfp-v2-" + digest(elf)[:20]
        k["buffer"] = Pubkey.create_with_seed(k["funder"], seed, k["loader"])
        assert self.account("buffer") is None
        before = {n: self.account(n) for n in k if n not in ("buffer", "funder", "program_data")}
        initial = self.balance("funder")
        start_pd = self.balance("program_data")
        deposit = self.vm.minimum_balance_for_rent_exemption(37 + len(elf))
        create = create_account_with_seed(dict(from_pubkey=k["funder"], to_pubkey=k["buffer"],
            base=k["funder"], seed=seed, lamports=deposit, space=37 + len(elf), owner=k["loader"]))
        init = self.ix("loader", pack("<I", 0), "buffer deployment-payer", {"buffer"})
        self.execute("create and initialize buffer", [create, init], payer="funder", budget=0)
        assert self.balance("buffer") == deposit
        for offset in range(0, len(elf), 880):
            part = elf[offset:offset+880]
            write = self.ix("loader", pack("<IIQ", 1, offset, len(part)) + part,
                            "buffer deployment-payer", {"buffer"}, {"deployment-payer"})
            self.execute("write", [write], payer="funder", budget=0)
        assert self.data("buffer") == pack("<IB", 1, 1) + bytes(k["deployment-payer"]) + elf
        upgrade = self.ix("loader", pack("<I", 3), "program_data program buffer funder rent clock deployment-payer",
                         {"program_data", "program", "buffer", "funder"}, {"deployment-payer"})
        if runner:
            self.vm = Agave(self.vm, runner, k)
        self.execute("upgrade", [upgrade], payer="funder", budget=1_400_000)
        now = self.data("program_data")
        assert now[:4] == pd[:4] and now[12:45] == pd[12:45]
        assert u64(now, 4) == self.vm.get_clock().slot
        assert now[45:] == elf.ljust(capacity, b"\0")
        assert not self.balance("buffer") and all(self.account(n) == a for n, a in before.items())
        fees = sum(r["fee"] for r in self.journal)
        excess = start_pd - self.balance("program_data")
        assert initial - self.balance("funder") == fees - excess
        result = dict(buffer=str(k["buffer"]), seed=seed, deposit=deposit, fees=fees, gross=fees+deposit,
                      spill=deposit+excess, program_data_excess=excess, program_data_after=self.balance("program_data"),
                      padded_hash=digest(now[45:]), writes=len(self.journal)-2, first=self.journal[0],
                      write=self.journal[1], last_write=self.journal[-2], upgrade=self.journal[-1])
        self.journal.clear()
        self.vm.warp_to_slot(self.vm.get_clock().slot + 1)
        return result

    def token(self, role):
        return u64(self.data(role))

    def withheld(self, role):
        d = self.data(role)
        assert d[-12:-8] == pack("<HH", 2, 8)
        return u64(d, len(d)-8)

    def transfer_taxed(self, amount=100_000_000_000_000):
        before = self.token("p1"), self.token("p2"), self.withheld("p2")
        ix = self.ix("token2022", pack("<BQB", 12, amount, 7), "p1 mint p2 payer", {"p1", "p2"}, {"payer"})
        self.execute("taxed transfer", [ix])
        assert self.token("p1") == before[0] - amount
        assert self.token("p2") == before[1] + amount * 92 // 100
        assert self.withheld("p2") == before[2] + amount * 8 // 100

    def recover(self, sources):
        r, custody = u64(self.data("inventory"), 12), self.token("custody")
        total = sum(self.withheld(n) for n in sources)
        before = [self.token(n) for n in sources]
        roles = "config inventory mint custody tax_authority token2022".split() + sources
        self.execute("Recover", [self.ix("program", PREFIX + pack("<BH", 1, len(sources)),
                     roles, {"inventory", "mint", "custody", *sources})])
        assert before == [self.token(n) for n in sources] and not any(map(self.withheld, sources))
        assert u64(self.data("inventory"), 12) == r + total and self.token("custody") == custody + total
        assert not self.withheld("custody") and not u64(self.data("mint"), 234)
        return total

    def pricing(self, amount, sell=True):
        pool = self.data("pool")
        x, y = [self.token(name) - sum(u64(pool, i+8*side) for i in (341, 357, 397))
                for side, name in [(1, "vault_htfp"), (0, "vault_wsol")]]
        if not sell:
            x, y = y, x
        return quote(amount, x, y, sell)

    def check_swap(self, before, q, sell=True):
        pool, h, w, native, withheld = before
        for offset, role in [(341, "protocol"), (357, "fund"), (397, "creator")]:
            i = offset + 8 * sell
            pool = changed(pool, i, u64(pool, i) + q[role])
        now = self.data("pool")
        assert pool[:381] == now[:381] and pool[389:] == now[389:]
        assert self.token("vault_htfp") - h == (q["net"] if sell else -q["output"])
        assert self.withheld("vault_htfp") == withheld + q["input_tax"]
        delta = -q["output"] if sell else q["net"]
        assert self.token("vault_wsol") - w == self.balance("vault_wsol") - native == delta

    def market(self):
        return (self.data("pool"), self.token("vault_htfp"), self.token("vault_wsol"),
                self.balance("vault_wsol"), self.withheld("vault_htfp"))

    def trade(self, sell):
        amount = 100_000_000_000_000 if sell else 100_000
        q = self.pricing(amount, sell)
        tokens = ["genesis_holding", "wrap"]
        vaults = ["vault_htfp", "vault_wsol"]
        programs = ["token2022", "legacy_token"]
        mints = ["mint", "wsol_mint"]
        if not sell:
            for pair in (tokens, vaults, programs, mints):
                pair.reverse()
        roles = ["initializer", "amm_authority", "amm_config", "pool", *tokens, *vaults, *programs, *mints, "observation"]
        net = q["output"] - q["output_tax"]
        start, end = tokens
        before = self.market()
        src, dst = self.token(start), self.token(end)
        unlocked = self.balance("wrap") - self.vm.minimum_balance_for_rent_exemption(165) - self.token("wrap")
        withheld = self.withheld("genesis_holding")
        swap = self.ix("amm", SWAP + pack("<QQ", amount, net), roles,
                       {"pool", "observation", *tokens, *vaults}, {"initializer"})
        ops = []
        if not sell:
            ops = [transfer(dict(from_pubkey=self.k["initializer"], to_pubkey=self.k["wrap"], lamports=amount)),
                   self.ix("legacy_token", b"\x11", "wrap", {"wrap"})]
        self.execute("sell" if sell else "wrap and buy", [*ops, swap], payer="initializer")
        assert self.token(start) == (src - amount if sell else src + unlocked)
        assert self.token(end) == dst + net
        assert self.withheld("genesis_holding") == withheld + q["output_tax"]
        self.check_swap(before, q, sell)
        return q

    def process(self, quantity, error=None, wrong=None):
        inv, vol, mint, cust = map(self.data, ("inventory", "volume", "mint", "custody"))
        seq = u64(vol, 59)
        self.k["temp"] = Pubkey.find_program_address(
            [b"htfp-tmp-wsol", bytes(self.k["mint"]), pack("<Q", seq)], self.k["program"])[0]
        roles = [wrong[1] if wrong and n == wrong[0] else n for n in ROLES]
        process = self.ix("program", PREFIX + pack("<BQ", 3, quantity), roles, WRITABLE, {"payer"})
        finalize = self.ix("program", PREFIX + pack("<BQ", 5, seq+1),
                          "config inventory volume instructions_sysvar", {"inventory", "volume"})
        if error is not None:
            return self.execute("Process refusal", [process, finalize], error)
        pool = self.market()
        payer, reserve, temp = map(self.balance, ("payer", "reserve", "temp"))
        q = self.pricing(quantity // 8 * 5)
        self.execute("Process and Finalize", [process, finalize])
        self.check_swap(pool, q)
        assert self.data("inventory") == changed(inv, 12, u64(inv, 12) - quantity)
        assert self.data("volume") == changed(vol, 59, seq+1)
        assert self.data("custody") == changed(cust, 64, u64(cust) - quantity)
        assert self.data("mint") == changed(mint, 36, u64(mint, 36) - quantity // 8 * 3)
        assert self.balance("reserve") == reserve + q["output"] and self.balance("payer") == payer - 5000
        assert self.balance("temp") == temp and (not temp or self.data("temp") == b"")
        return dict(**q, burned=quantity // 8 * 3, booked_after=u64(self.data("inventory"), 12))

    def redeem(self, refuse=False, wrong_payee=False):
        amount = 10**15
        reserve, payee = self.balance("reserve"), self.balance("participant-two")
        before, mint = self.data("p1"), self.data("mint")
        storage = self.account("reserve_storage")
        want = (reserve - u64(storage.data, 9)) * amount // u64(mint, 36)
        data = PREFIX + pack("<BQQ", 2, amount, want + refuse) + bytes(self.k["participant-two"]) + bytes(2)
        ix = self.ix("program", data, "config inventory mint p1 reserve participant-two payer token2022 system reserve_storage",
                     {"inventory", "mint", "p1", "reserve", "participant-two"}, {"payer"})
        if wrong_payee:
            metas = list(ix.accounts)
            metas[5] = AccountMeta(self.k["initializer"], False, True)
            self.execute("payee mismatch", [Instruction(ix.program_id, data, metas)], "Custom(7005)")
            return
        self.execute("Redeem minimum + 1" if refuse else "Redeem", [ix], "Custom(7009)" if refuse else None)
        if not refuse:
            assert self.balance("reserve") == reserve - want and self.balance("participant-two") == payee + want
            assert self.data("mint") == changed(mint, 36, u64(mint, 36) - amount)
            assert self.data("p1") == changed(before, 64, u64(before) - amount)
            assert self.account("reserve_storage") == storage
        return want

    def cycle(self):
        rights = {n: self.account(n) for n in ("lp", "lp_mint", "config", "reserve_storage", "amm_config")}
        reserve = self.balance("reserve")
        supply = u64(self.data("mint"), 36)
        self.transfer_taxed()
        buy, sell = self.trade(False), self.trade(True)
        recovered = self.recover(["p2", "genesis_holding", "vault_htfp"])
        process = self.process(recovered // 8 * 8)
        refused_payout = self.redeem(True)
        payout = self.redeem()
        assert refused_payout == payout
        assert all(self.account(n) == a for n, a in rights.items())
        assert self.withheld("vault_htfp") == process["input_tax"]
        assert self.token("custody") == recovered % 8 == process["booked_after"]
        assert u64(self.data("mint"), 36) == supply - 10**15 - process["burned"]
        return dict(buy=buy, sell=sell, recovered=recovered, process=process, supply=u64(self.data("mint"), 36),
                    reserve=self.balance("reserve"), redemption=reserve + process["output"] - self.balance("reserve"),
                    wrap_end=self.token("wrap"), holding_end=self.token("genesis_holding"))

    def replace(self, name, data):
        # Only for isolated dependency scenarios, never for the upgrade or reference cycle.
        a = self.account(name)
        self.vm.set_account(self.k[name], Account(a.lamports, data, a.owner, a.executable, a.rent_epoch))

    def variant(self, fee, disable, double=None):
        self.transfer_taxed()
        quantity = self.recover(["p2"])
        assert quantity == 8_000_000_000_000
        cfg = bytearray(self.data("amm_config"))
        if disable:
            cfg[9] = 1
        if fee:
            cfg[36:44] = pack("<Q", 123_456_789)
        self.replace("amm_config", bytes(cfg))
        obs = bytearray(self.data("observation"))
        then = self.vm.get_clock().unix_timestamp - 20
        obs[8] = 1
        obs[43:51] = obs[4043:4051] = pack("<Q", then)
        self.replace("observation", bytes(obs))
        if double:
            self.install_double(double)
        result = self.process(quantity)
        assert self.data("amm_config") == bytes(cfg)
        assert self.data("observation")[9:11] == pack("<H", 0 if double else 1)
        assert u64(self.data("observation"), 4043) == then + 20
        return result

    def install_double(self, double):
        amm = self.account("amm")
        key = Pubkey.from_bytes(amm.data[4:])
        pd = self.vm.get_account(key)
        self.vm.set_account(key, Account(pd.lamports, pd.data[:45] + double, pd.owner, False, pd.rent_epoch))
        self.vm.set_account(self.k["amm"], amm)

    def outage(self):
        quantity = 8_000_000_000_000
        self.process(8, "Custom(7006)")
        self.transfer_taxed()
        pool = self.account("pool")
        self.vm.set_account(self.k["pool"], Account(0, b"", Pubkey.default()))
        assert self.recover(["p2"]) == quantity
        self.process(quantity, "Custom(7025)")
        old = self.balance("reserve")
        self.execute("ordinary SOL deposit", [transfer(dict(
            from_pubkey=self.k["payer"], to_pubkey=self.k["reserve"], lamports=7_000))])
        assert self.balance("reserve") == old + 7_000
        topup = self.ix("program", PREFIX + pack("<BQQ", 7, 650_240, 1),
                        "payer reserve reserve_storage system", {"payer", "reserve", "reserve_storage"}, {"payer"})
        self.execute("covered rent", [topup], "Custom(7030)")
        self.redeem(wrong_payee=True)
        payout = self.redeem()
        assert self.balance("reserve") == old + 7_000 - payout
        assert self.token("custody") == u64(self.data("inventory"), 12) == quantity
        self.vm.set_account(self.k["pool"], pool)
        self.process(0, "Custom(7006)")
        self.process(quantity - 1, "Custom(7006)")
        self.process(quantity + 8, "Custom(7006)")
        self.process(8, "Custom(7008)")
        self.process(quantity, "Custom(7001)", ("vault_htfp", "p2"))
        for name, offset, code in [
            ("amm_config", i, 7025) for i in (0, 8, 10, 12, 20, 28, 44, 76, 108, 116, 124)
        ] + [("pool", i, 7025) for i in (0, 8, 40, 72, 136, 389, 390)] + [
            ("observation", 0, 7025), ("observation", 11, 7025), ("volume", 11, 7018)
        ]:
            original = self.data(name)
            self.replace(name, original[:offset] + bytes([original[offset] ^ 1]) + original[offset+1:])
            self.process(quantity, f"Custom({code})")
            self.journal[-1]["mutation"] = [name, offset]
            self.replace(name, original)
        for name, offset, value in [("pool", 329, 4), ("amm_config", 9, 2),
                                    ("observation", 8, 2), ("observation", 9, 100)]:
            original = self.data(name)
            self.replace(name, original[:offset] + bytes([value]) + original[offset+1:])
            self.process(quantity, "Custom(7025)")
            self.journal[-1]["mutation"] = [name, offset, value]
            self.replace(name, original)
        obs = self.data("observation")
        self.replace("observation", obs[:-1])
        self.process(quantity, "Custom(7025)")
        self.replace("observation", obs)
        # Ordinary credits must remain outside the actual swap proceeds.
        rent = self.vm.minimum_balance_for_rent_exemption(165)
        advance = rent + 1_000
        self.execute("external native surplus and temporary prefunding", [
            transfer(dict(from_pubkey=self.k["initializer"], to_pubkey=self.k[role], lamports=amount))
            for role, amount in [("vault_wsol", 100_000), ("temp", advance)]], payer="initializer")
        first, second = self.process(quantity // 2), self.process(quantity // 2)
        assert first["booked_after"] == quantity // 2 and second["booked_after"] == 0
        assert self.balance("vault_wsol") - self.token("vault_wsol") - u64(self.data("vault_wsol"), 113) == 100_000
        return dict(first=first, second=second, payout=payout)

    def boundaries(self):
        # Large synthetic transfer through Token-2022, no balance edits.
        self.transfer_taxed(1_500_000_000_000_000_000)
        assert self.recover(["p2"]) == 120_000_000_000_000_000
        x = self.token("vault_htfp")
        assert x % 500 == 0
        q = x // 500 * 8
        self.process(q + 8, "Custom(7020)")
        first = self.process(q)
        assert first["gross"] == x // 100
        x += first["net"] - first["creator"] - first["fund"] - first["protocol"]
        second = self.process(x // 500 * 8)
        assert first["gross"] < second["gross"] <= x // 100
        return dict(first=first, second=second, checks=self.journal)

    def rent_rise(self):
        # Separate, explicitly synthetic future Rent under a pool outage.
        self.vm.set_account(self.k["pool"], Account(0, b"", Pubkey.default()))
        original = self.balance("reserve")
        old_basis = u64(self.data("reserve_storage"), 9)
        self.vm.set_rent(Rent(5_081, 1.0, 50))
        gap = self.vm.minimum_balance_for_rent_exemption(0) - old_basis
        assert gap == 128
        ix = self.ix("program", PREFIX + pack("<BQQ", 7, old_basis, gap),
                     "payer reserve reserve_storage system", {"payer", "reserve", "reserve_storage"}, {"payer"})
        payer = self.balance("payer")
        self.execute("sponsored top-up", [ix])
        assert self.balance("payer") == payer - gap - 5000
        assert self.balance("reserve") == original + gap
        assert u64(self.data("reserve_storage"), 9) == old_basis + gap
        self.execute("stale top-up", [ix], "Custom(7030)")
        assert self.redeem() == 10_000
        return self.journal

    def execution_failure(self, double):
        self.transfer_taxed()
        quantity = self.recover(["p2"])
        # The test double rejects an unseeded ring after both token transfers.
        self.install_double(double)
        logs = self.process(quantity, "InvalidArgument")
        assert any("HTFP Process native swap" in log for log in logs)
        swap = logs[logs.index("Program log: HTFP Process native swap"):]
        for name in ("token2022", "legacy_token"):
            assert f"Program {self.k[name]} success" in swap
        obs = bytearray(self.data("observation"))
        then = self.vm.get_clock().unix_timestamp - 20
        obs[8] = 1
        obs[43:51] = obs[4043:4051] = pack("<Q", then)
        for scenario in range(1, 6):
            obs[-1] = scenario
            self.replace("observation", bytes(obs))
            logs = self.process(quantity, "Custom(7013)" if scenario <= 2 else "Custom(7025)")
            assert f"Program {self.k['amm']} success" in logs
            self.journal[-1]["after_cpi_case"] = scenario


def run(snapshot, elf, double, runner):
    def fresh():
        bank = Bank(snapshot)
        upgrade = bank.upgrade(elf, runner)
        return bank, upgrade

    old = Bank(snapshot)
    old.vm = Agave(old.vm, runner, old.k) if runner else old.vm
    baseline = old.cycle()
    bank, upgrade = fresh()
    actual = bank.cycle()
    assert baseline == actual
    outage, _ = fresh()
    recovery = outage.outage()
    failure, _ = fresh()
    failure.execution_failure(double)
    bounds, _ = fresh()
    rent, _ = fresh()
    variants = []
    for mode in range(8):
        other, _ = fresh()
        q = other.variant(mode & 1, mode & 2, double if mode & 4 else None)
        if variants:
            assert variants[0]["settlement"] == q
        variants.append(dict(creation_fee_changed=bool(mode & 1), disabled=bool(mode & 2), cadence_double=bool(mode & 4),
                             settlement=q, **other.journal[-1]))
    return dict(capture=CAPTURE, slot=snapshot["contextSlot"], candidate=digest(elf), baseline=BASELINE,
                cadence_double=digest(double), upgrade=upgrade, baseline_cycle=old.journal,
                candidate_cycle=bank.journal, identical_economics=actual, variants=variants,
                boundary=bounds.boundaries(), synthetic_rent=rent.rent_rise(),
                outage_recovery=recovery, outage_checks=outage.journal, failed_cpi=failure.journal[-6:])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("snapshot", "candidate", "cadence", "runner"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    snap, elf = args.snapshot.read_bytes(), args.candidate.read_bytes()
    assert digest(Path(solders.__file__).read_bytes()) == "648e13d02ec2e8555d751e38980e01faa5cbb47c2e7d7262f3a2103caa3afa02"
    assert digest(snap) == CAPTURE and digest(elf) == "db1c1038f538340d399d2c713fdc122ceb341dc52aa88a72a69502199ccd7657"
    double = args.cadence.read_bytes()
    assert digest(double) == "33417d98ad6a34b6c90b59218e44e72934846f71517aab9f8f5ee6bf23edeac1"
    print(json.dumps(run(json.loads(snap), elf, double, args.runner), indent=2))
