"""Rehearse locally and obtain read-only quotes for unsigned Devnet message shapes."""
import argparse
from base64 import b64encode
import json
from pathlib import Path
import sys
import time
from solders.hash import Hash
from solders.message import Message
from replay import Bank, CAPTURE, digest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.devnet_readback.check import GENESIS, FINAL, proposal, rpc

if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--snapshot", type=Path, required=True)
    args.add_argument("--candidate", type=Path, required=True)
    args.add_argument("--runner", type=Path, required=True)
    args.add_argument("--messages", type=Path, required=True)
    opts = args.parse_args()
    snap, elf = opts.snapshot.read_bytes(), opts.candidate.read_bytes()
    assert digest(snap) == CAPTURE
    binding = proposal(elf)
    bank = Bank(json.loads(snap))
    plan = bank.upgrade(elf, opts.runner)
    bank.cycle()
    # Persist only blockhash-free review messages. Never sign, simulate publicly or submit.
    assert len(bank.messages) == plan["writes"] + 8
    encoded, quotes = [], {}
    for label, msg in bank.messages:
        blank = Message.new_with_compiled_instructions(
            msg.header.num_required_signatures, msg.header.num_readonly_signed_accounts,
            msg.header.num_readonly_unsigned_accounts, msg.account_keys, Hash.default(), msg.instructions)
        encoded.append(dict(action=label, message=b64encode(bytes(blank)).decode()))
    with opts.messages.open("x") as out:
        json.dump(dict(genesis=GENESIS, candidate=binding, messages=encoded), out, indent=2)
    assert rpc("getGenesisHash", []) == GENESIS
    recent = rpc("getLatestBlockhash", [FINAL])
    blockhash = Hash.from_string(recent["value"]["blockhash"])
    for label, msg in bank.messages:
        if label == "write":
            label = "full write" if len(bytes(msg)) > 1000 else "last write"
        if label in quotes:
            continue
        n = msg.header.num_required_signatures
        wire = Message.new_with_compiled_instructions(n, msg.header.num_readonly_signed_accounts,
            msg.header.num_readonly_unsigned_accounts, msg.account_keys, blockhash, msg.instructions)
        quote = rpc("getFeeForMessage", [b64encode(bytes(wire)).decode(), FINAL])
        assert quote["value"] == 5000 * n
        quotes[label] = dict(slot=quote["context"]["slot"], fee=quote["value"],
                             packet=1 + n * 64 + len(bytes(wire)), message_hash=digest(bytes(wire)))
        time.sleep(0.35)
    print(json.dumps(dict(binding=binding, quotes=quotes, unsigned=len(encoded),
                          messages_sha256=digest(opts.messages.read_bytes())), indent=2))
