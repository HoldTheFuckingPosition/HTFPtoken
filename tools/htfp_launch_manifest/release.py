"""Generate typed, non-executable HTFP release bindings. No network or signing."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import pack, unpack_from
import sys
from urllib.parse import urlsplit

from solders.pubkey import Pubkey
from solders.token.associated import get_associated_token_address as ata

from . import checker, opening

LOCAL = Path(__file__).with_name("LOCAL_RELEASE.json")
LOCAL_HASH = "8578db8f9db852867a4fb532b47b1f74eb71186e8ec6a4d97e3a323f824d03d2"
PROGRAM = "CseQKCWvi4EA2o3oa11Age4p4xKWSLuzjWCzitASrPJu"
RESERVE = "33S4fefxDJ9Bz6KmHns37uvwcWSPQnsEyopAZ6YtJpdo"
PRODUCTION = {
    "genesis": "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d",
    "cpmm": "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "locker": "LockrWmn6K5twhz3y9w1dQERbmgSaRkfnTeTKbpofwE",
    "create_fee_receiver": "DNXgeM9EiiaAbaWvwjHj9fQQLAX5ZsfHyvmYUNRAdNC8",
}
PK = Pubkey.from_string
TOKEN = PK("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
LEGACY = PK("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
WSOL = PK("So11111111111111111111111111111111111111112")
INSTRUCTIONS = PK("Sysvar1nstructions1111111111111111111111111")
LOADER = PK("BPFLoaderUpgradeab1e11111111111111111111111")
SUPPLY = 10**19
MAX = 2**64 - 1
ROLES = """PROGRAM MINT TOKEN2022 SYSTEM RESERVE INITIALIZER GENESIS_HOLDING GENESIS_OWNER
CONFIG INVENTORY TAX_AUTHORITY CUSTODY AMM AMM_CONFIG LEGACY_TOKEN WSOL_MINT INSTRUCTIONS_SYSVAR
AMM_AUTHORITY POOL LP_MINT VAULT_WSOL VAULT_HTFP OBSERVATION VOLUME SETTLE_AUTHORITY""".split()
EVIDENCE = "network dependencies wallets ledger rounding metadata opening authority_plan independent_review"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).digest()


def fields(obj, names):
    need(type(obj) is dict and obj.keys() == set(names.split()), f"expected exact fields {names}")
    return obj


def number(text):
    checker._integer(text, "release")
    return int(text)


def fingerprint(text):
    need(type(text) is str and re.fullmatch("[0-9a-f]{64}", text) and int(text, 16), "SHA-256")
    return bytes.fromhex(text)


def decode(raw):
    need(0 < len(raw) <= 1_048_576, "input size")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=checker._pairs,
                      parse_constant=checker._nonfinite)


def actor(value):
    need(type(value) is str and 32 <= len(value) <= 44, "actor key")
    pk = PK(value)
    need(str(pk) == value and pk.is_on_curve() and pk != Pubkey.default(), "invalid signer")
    return pk


def metadata(doc, mint):
    meta = fields(doc["metadata"], "name symbol uri content_utf8 content_sha256")
    values = [meta[n] for n in ("name", "symbol", "uri")]
    for field in values:
        need(type(field) is str and field.strip() == field and field.isprintable() and field, "metadata field")
    link = urlsplit(meta["uri"])
    need(link.scheme in ("https", "ipfs", "ar") and link.hostname and not link.username
         and not link.password and not link.fragment, "metadata URI")
    need(type(meta["content_utf8"]) is str, "metadata bytes")
    raw = meta["content_utf8"].encode()
    content = decode(raw)
    need(type(content) is dict and all(content.get(k) == meta[k] for k in ("name", "symbol"))
         and digest(raw) == fingerprint(meta["content_sha256"]), "metadata content")
    encoded = [s.encode() for s in values]
    value = bytes(32) + bytes(mint) + b"".join(pack("<I", len(s)) + s for s in encoded) + bytes(4)
    need(350 + len(value) <= 65535, "mint length")
    return value, digest(raw)


def ledger(funding):
    fields(funding, "pool_lamports reserve_lamports participants")
    participants = funding["participants"]
    need(type(participants) is list and participants, "funded participants")
    pool, reserve = (number(funding[k]) for k in ("pool_lamports", "reserve_lamports"))
    funded = pool + reserve
    need(pool and reserve and funded <= MAX and pool in div_floor_ceil(4 * funded, 5), "80/20 split")
    wallets, contributed, allocated = [], 0, 0
    for row in participants:
        fields(row, "wallet lamports raw")
        wallets.append(actor(row["wallet"]))
        value, raw = number(row["lamports"]), number(row["raw"])
        need(value and raw and raw in div_floor_ceil(SUPPLY * 55 // 100 * value, funded), "pro rata")
        contributed += value
        allocated += raw
    need(contributed == funded and allocated == SUPPLY * 55 // 100, "allocation conservation")
    return wallets, pool


def div_floor_ceil(n, d):
    return n // d, (n + d - 1) // d


def derive(doc):
    program, amm, locker = PK(PROGRAM), PK(doc["cpmm"]), PK(doc["locker"])
    mint, founder, fee = (actor(doc[k]) for k in ("mint", "founder", "fee_key"))
    need(bytes(WSOL) < bytes(mint), "wSOL must be token 0")
    cfg = doc["config_hex"]
    need(type(cfg) is str and re.fullmatch("[a-f0-9]{472}", cfg), "AmmConfig layout")
    config = bytes.fromhex(cfg)
    index = unpack_from("<H", config, 10)[0]
    address, bump = Pubkey.find_program_address([b"amm_config", pack(">H", index)], amm)
    need(str(address) == doc["config"] and config[:10] == bytes.fromhex("daf42168cbcb2b6f") +
         bytes([bump, 0]), "AmmConfig identity or availability")
    t, c, p, f, share = (unpack_from("<Q", config, pos)[0] for pos in (12, 108, 20, 28, 116))
    need(doc["fee_mode"] == "BothToken" and (t, c) == (2500, 500)
         and p + f <= 1_000_000 and share <= 1_000_000, "launch rates")

    def pda(owner, *seeds):
        return Pubkey.find_program_address([bytes(s) for s in seeds], owner)[0]

    reserve, reserve_bump = Pubkey.find_program_address([b"sol-vault"], program)
    need(str(reserve) == RESERVE == doc["reserve"] and doc["program"] == PROGRAM, "D33 binding")
    keys = dict(PROGRAM=program, MINT=mint, TOKEN2022=TOKEN, SYSTEM=Pubkey.default(), RESERVE=reserve,
                INITIALIZER=founder, GENESIS_HOLDING=ata(founder, mint, TOKEN), GENESIS_OWNER=founder,
                AMM=amm, AMM_CONFIG=address, LEGACY_TOKEN=LEGACY, WSOL_MINT=WSOL,
                INSTRUCTIONS_SYSVAR=INSTRUCTIONS, PROGRAM_DATA=pda(LOADER, program))
    bumps = []
    for role, name in (("CONFIG", "config"), ("INVENTORY", "inventory"), ("TAX_AUTHORITY", "tax-authority"),
                       ("CUSTODY", "tax-custody"), ("VOLUME", "volume"), ("SETTLE_AUTHORITY", "settle-auth"),
                       ("RESERVE_STORAGE", "reserve-storage")):
        keys[role], bump = Pubkey.find_program_address([b"htfp-" + name.encode(), bytes(mint)], program)
        bumps.append(bump)
    pool = pda(amm, b"pool", address, WSOL, mint)
    lp, auth = pda(amm, b"pool_lp_mint", pool), pda(locker, b"lock_cp_authority_seed")
    keys.update(POOL=pool, LP_MINT=lp, AMM_AUTHORITY=pda(amm, b"vault_and_lp_mint_auth_seed"),
                VAULT_WSOL=pda(amm, b"pool_vault", pool, WSOL), VAULT_HTFP=pda(amm, b"pool_vault", pool, mint),
                OBSERVATION=pda(amm, b"observation", pool), CREATOR_SHARE=pda(amm, b"creator_fee_share", founder, address),
                LOCKER=locker, LOCK_AUTHORITY=auth, POSITION=pda(locker, b"locked_liquidity", fee),
                ESCROW=ata(auth, lp, LEGACY), FEE_KEY=fee, FEE_KEY_ATA=ata(founder, fee, LEGACY),
                LP_ATA=ata(founder, lp, LEGACY), WSOL_ATA=ata(founder, WSOL, LEGACY))
    need(len(set(keys.values())) == len(keys) - 1, "aliased identities")
    return keys, bytes(bumps[:4] + [reserve_bump]), config, (t, c, p, f)


def generate(raw, reviewed=None):
    doc = fields(decode(raw), """schema mode program reserve genesis mint founder team marketing fee_key
                 metadata scheduling_epoch activation_epoch open_time capture_slot cpmm locker create_fee_receiver
                 config config_hex fee_mode images ata_sha256 runtime_sha256 funding evidence""")
    need(doc["schema"] == "HTFP_RELEASE_V1", "release schema")
    synthetic = doc["mode"] == "SYNTHETIC_OFFLINE"
    need(synthetic or doc["mode"] == "PRODUCTION", "unsupported release mode")
    era, active, opened, slot = (number(doc[k]) for k in
                                 ("scheduling_epoch", "activation_epoch", "open_time", "capture_slot"))
    need(active == era + 2 and 0 < opened < 2**63 and slot, "schedule")
    keys, bumps, config, rates = derive(doc)
    recipients, pool = ledger(doc["funding"])
    wallets = [actor(doc[k]) for k in ("mint", "founder", "fee_key", "team", "marketing")] + recipients
    need(len(wallets) == len(set(wallets)), "wallet alias")
    need(not set(wallets[3:]).intersection(keys.values())
         and not set(wallets).intersection([PK(doc["create_fee_receiver"])]), "destination alias")
    inline, content_hash = metadata(doc, keys["MINT"])
    images = fields(doc["images"], "AMM TOKEN2022 LEGACY_TOKEN LOCKER")
    pins = {}
    for key, image in images.items():
        fields(image, "sha256 size")
        size = number(image["size"])
        need(0 < size < 2**32, "image length")
        pins[key] = fingerprint(image["sha256"]) + pack("<IQ", size, slot)
    local_raw = LOCAL.read_bytes()
    need(digest(local_raw).hex() == LOCAL_HASH, "offline fixture changed")
    if synthetic:
        need(reviewed is None and raw == local_raw, "unreviewed or mixed synthetic profile")
    else:
        verify_production(doc, decode(local_raw), wallets)
        need(reviewed == digest(raw).hex(), "missing or different independently reviewed input digest")

    ordered = b"".join(bytes(keys[k]) for k in ROLES)
    genesis = (b"HTFP_META_PRD_V2" + bytes([2, 0, 5, 1]) + ordered[:384] +
               pack("<QQQBQHHQ", era, era, active, 7, SUPPLY, 0, 800, MAX) + bumps +
               digest(inline) + content_hash + digest(raw) + pack("<BQ", synthetic, opened))
    market = (b"HTFP_TAX_PRD_V02" + pack("<H", 2) + digest(genesis) + pack("<H", 25) + ordered +
              pins["AMM"] + pins["TOKEN2022"] + pins["LEGACY_TOKEN"] +
              fingerprint(doc["ata_sha256"]) + fingerprint(doc["runtime_sha256"]) + digest(config) +
              pack("<QQ", 1, 100) + bytes(32) + pack("<6Q", SUPPLY * 35 // 100, pool, *rates) +
              pack("<BB8H6B", 1, 0, 175, 20, 89, 350 + len(inline), 178, 637, 236, 4075, 1, 3, 4, 5, 1, 2) +
              digest(pins["LOCKER"]) + digest(raw) + pack("<HQQ", 800, active, MAX))
    need(len(genesis) == 559 and len(market) == 1282, "record length")
    binary = genesis + market + digest(market)
    info = dict(inputs=doc, input_sha256=digest(raw).hex(), roles={k: str(v) for k, v in keys.items()},
                inline_metadata_sha256=digest(inline).hex(), commitment=digest(genesis).hex(),
                processing_commitment=digest(market).hex(), binding_sha256=digest(binary).hex(),
                config_sha256=digest(config).hex(), approval="NOT_ESTABLISHED")
    return binary, info


def verify_production(doc, local, wallets):
    need(all(doc[k] == v for k, v in PRODUCTION.items()), "network or official market identity")
    fields(doc["evidence"], EVIDENCE)
    for pin in doc["evidence"].values():
        fingerprint(pin)
    excluded = {local[k] for k in ("mint", "founder", "team", "marketing", "fee_key")}
    excluded.update(row["wallet"] for row in local["funding"]["participants"])
    # Published pilot roles and the additional disposable actors from the signed bank test.
    excluded.update({
        "7kmK5pDzV99ZrJjJhokmdA6VWYAyouNSLqxi5SViMqRp",
        "CEBdMYWyxAQDA7DsntZbqunriZW2TarGyLL4rnZvYYah",
        "DLWXe1SqM28ia1X6b3xRQvdi4vRHG9FFEwvKWrQc8n1Y",
        "8CSrB86ydGTHuDPiRwY7RWEeXoCQiHATaM8J2raLXgwT",
        "4WKQg3Sm8bvHS8DBmxoiMMi4Fev4mJU6ZLwGSTg6jDna",
        "13XK1QBzZGXfVZ26CEseVVzGcV5LtfFt2q4eMVWAMDpc",
        "2XAtxmef4i5PpLQnQU3YwXuGyBCMqXZMkqiahQNte46k",
        "639CLMpqiz3FS64xChfc5denTieVEASGZttGSyyY7DBC",
        "BJ6mQPnK3HzbCXMxvrxRYXcwbAqiT9inajuKueb8jwVZ",
        "G9b71xFskjmo9ETsJ339icYhDvsNQXwz8R1zHBpxiXfN",
        "9UPcnddkUWaD3ZB4zG4kkYE8J4iQeDRHxiwwsNCFvysz",
        "2E9XUF7GDowoZsSsfSax7xk9Fp38pkZirzSwbY3hHaZD",
        "27fxfpTVun3zAjtjLYd813ZJkGZJjEnPSRU7mv55UswY",
        "GNXEA8bcSmwWaaZt1ib4gUNPM9YvcLjL4Sx616kJ2trp",
        "3FWnGRHCk6wctgSwp6TVrszDcZ79qfgzbZhKFbMe8Nmu",
        "4Lj77peEUP8s1Xn9gqz8qVBpnqegAqqquTVgJMbFxpaw",
    })
    need(not any(str(pk) in excluded for pk in wallets), "test wallet or mint")
    for role in ("AMM", "LOCKER"):
        need(doc["images"][role]["sha256"] != local["images"][role]["sha256"], "fixture image")
    need(doc["config_hex"] != local["config_hex"] and doc["scheduling_epoch"] != local["scheduling_epoch"]
         and doc["open_time"] != local["open_time"], "test configuration or clock")
    meta = doc["metadata"]
    host = urlsplit(meta["uri"]).hostname.rstrip(".")
    need(host not in ("example.com", "example.net", "example.org", "localhost")
         and not host.endswith((".invalid", ".example", ".test", ".localhost"))
         and meta["content_sha256"] != local["metadata"]["content_sha256"], "synthetic metadata")


def verify_opening(dossier, info):
    """Match the post-scheduling evidence to the exact compiled market tuple."""
    proof = opening.calculate(dossier)
    roles, inputs = info["roles"], info["inputs"]
    identity = b"".join(bytes(PK(roles[k])) for k in ("AMM", "POOL", "MINT"))
    need(proof["market_identity_sha256"] == digest(identity).hex()
         and proof["proposed_open_time_s"] == inputs["open_time"]
         and proof["funding_observation_consistent"] is True
         and all(proof[k] == inputs[k] for k in ("mint", "scheduling_epoch", "activation_epoch"))
         and proof["genesis_hash"] == inputs["genesis"], "opening proof differs from release")
    return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--reviewed-sha256")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", type=Path)
    parser.add_argument("--opening", type=Path, help="verify a landed schedule and funding window")
    parser.add_argument("--binary-stdout", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    need(args.input.is_file() and args.input.stat().st_size <= 1_048_576, "input file")
    binary, info = generate(args.input.read_bytes(), args.reviewed_sha256)
    if args.opening:
        info["opening"] = verify_opening(opening.load_dossier(args.opening), info)
    if args.check:
        need(args.check.is_file() and args.check.stat().st_size == len(binary)
             and args.check.read_bytes() == binary, "binding does not match input")
    if args.output:
        with args.output.open("xb") as out:
            out.write(binary)
    if args.binary_stdout:
        sys.stdout.buffer.write(binary)
    else:
        print(json.dumps(info, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, checker.InputError, RecursionError) as error:
        sys.exit(f"Release refused: {error}")
