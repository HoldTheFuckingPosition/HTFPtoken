"""Adapter for the isolated, unsigned Agave 4.2 SVM test process."""
from base64 import b64encode, b64decode
import json
import subprocess

from solders.account import Account
from solders.pubkey import Pubkey


def encode(data):
    return b64encode(data).decode("ascii")


class Agave:
    def __init__(self, base, runner, keys):
        self.base, self.runner = base, runner
        self.k, self.changes = keys, {}

    def __getattr__(self, name):
        return getattr(self.base, name)

    def set_account(self, key, account):
        self.changes[key] = account

    def get_account(self, key):
        return self.changes[key] if key in self.changes else self.base.get_account(key)

    def get_balance(self, key):
        a = self.get_account(key)
        return a.lamports if a else 0

    def request(self, tx):
        rows = {}
        keys = set(tx.message.account_keys) | {self.k["clock"], self.k["rent"]}
        for key in list(keys):
            a = self.get_account(key)
            if a and a.executable and a.owner == self.k["loader"]:
                keys.add(Pubkey.from_bytes(a.data[4:36]))
        for key in keys:
            a = self.get_account(key)
            if a:
                rows[str(key)] = dict(owner=str(a.owner), executable=a.executable, lamports=a.lamports,
                                      data=[encode(a.data), "base64"], rentEpoch=a.rent_epoch)
        return json.dumps(dict(tx=encode(bytes(tx)), accounts=rows)) + "\n"

    def run(self, tx):
        out = subprocess.run([self.runner], input=self.request(tx), text=True, capture_output=True, check=True)
        result = json.loads(out.stdout)
        assert not (result["error"] or "").startswith("runner:"), result["error"]
        assert result["fee"] == 5000 * len(tx.signatures)
        for key, row in result["accounts"].items():
            self.changes[Pubkey.from_string(key)] = None if row is None else Account(
                row["lamports"], b64decode(row["data"][0], validate=True), Pubkey.from_string(row["owner"]),
                row["executable"], row["rentEpoch"])
        return result["error"], result["cu"], result["logs"]
