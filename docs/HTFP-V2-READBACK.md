# Devnet V2 finalized readback · 28 December 2026

The [E1216 launch](HTFP-V2-DEVNET-E1216-RECEIPTS.md) remains the reference for
the initialized application. A new read of [Solana Devnet](https://solana.com/developers/docs/references/clusters)
returned genesis `EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG`. The rehearsal
snapshot is [one finalized bank](https://solana.com/developers/docs/rpc/http/getmultipleaccounts)
at slot **537840927**, epoch 1245, Clock 1798416229. The local file
`readback/accounts.json` has SHA-256
`fa2353d31ccbb636c12b5abaa031debd03c61076101609a2482b1c5e8151ebad`.

## Historical comparison

Retained E1216 post-pool accounts at slot 525613587 have file SHA-256
`237818dcec15f2716909d3b1025d651d9a1b6ada28915a456bcdc3109f5ff9e2`.
[Historical fingerprints](../tools/devnet_readback/e1216.json) bind raw 32-byte
address, 32-byte owner, one executable byte, little-endian u64 lamports
(only in `full`) and all decoded data, in order, with SHA-256. All 22 application,
market and distribution accounts matched. All eight shared dependencies matched
apart from excluded balances. In particular, lamports on the shared legacy
Token program and wSOL mint changed. Their data remained identical. The shared
pool-creation fee receiver also changed balance outside this pool.

This strict release comparison detects drift before proposing an upgrade.
A difference calls for a new reconciliation. Runtime swap admission follows
the [V2 compatibility rule](HTFP-V2-RAYDIUM.md). No RPC result grants
authority or proves which signer remains available today.

| Role | Verified finalized state |
| --- | --- |
| [Program, ProgramData and upgrade authority](HTFP-V2-DEVNET-INSTALLATION.md) | Same Loader V3 links and authority, installed slot 525194904, 237904 executable bytes, ProgramData 237949 bytes and 1209431160 lamports. |
| [Mint and canonical withholding PDA](../programs/htfp-devnet-processor/profiles/isolated-devnet-v2-2500-2500.rs) | 459 bytes, supply 10000000000000000000 base units at 7 decimals. Mint, freeze and fee configuration authorities absent. Withholding authority `99GzntQ4HtzHyfpTsSog5CY4ikuruEYqtdRAuQTiVYqh`. E1216 zero fee, E1218 active 800 bps, both caps u64::MAX. Metadata pointer fixed to mint, test update authority 8CSr, URI empty. |
| Reserve and rent record | 100650240 lamports, of which 650240 recorded technical, leaving exactly 100000000 economic. Live rent is lower. No top-up or release of the technical difference. |
| Config, custody, Inventory, Volume | Custody spendable and withheld zero, booked zero, idle 89-byte Volume V2, sequence zero. Commitment `581b50b271ca5aba3febc35c4906d1ba4181b855375c3c35a4f0ec77157c3168`. |
| [Official CPMM](https://docs.raydium.io/reference/program-addresses) | Same pool, vaults, observation and tier 0. Status 0, Clock past 1795765688, BothToken enabled, trade and creator 2500 ppm each. Protocol and fund shares 120000 and 40000 ppm. Default creator protocol share zero, creator-specific PDA absent. |
| Vaults and LP | 3500000000000000000 spendable HTFP base units, zero withheld, 400000000 wSOL base units with 1488440 native rent. Six fee liabilities zero. All 37416573867639 issued LP at the creator ATA `5Lym9785jrkm4vd4wJT7ZguKXDNr7TntP5FtxeVp6CvP`. Pool accounting includes 100 additional virtual units. |

| Executable | SHA-256 over Loader V3 bytes after the 45-byte header |
| --- | --- |
| HTFP | `924ca1e2c7a6921c751a6549bf66bc1f2da76d88ea633b351fef480a160e7898` |
| Raydium | `30a9273dda17d7b3513889af1dab1185d9facc4756a6edf36c42f30ba228d8d1` |
| Token-2022 | `b781b71d230a9910de4d3c103e72608f597fc73c83ee207242ac82b708382a6a` |
| Legacy Token | `8190d3f7ceb6cb7a7a8d8924bff89f9f611e15ce1f806f2b6237f3311a98f697` |

## Public role reconciliation

Offline verification against the retained 252 installation and 11 economic
originals checked all 267 historical signatures, the fee payers, 27 build
identities and five dedicated role addresses. The old Buffer is absent.
No signer material was accessed.

| Devnet role | Public address | Lamports | Whole HTFP in the allocation |
| --- | --- | ---: | ---: |
| Historical funding source | `4WKQg3Sm8bvHS8DBmxoiMMi4Fev4mJU6ZLwGSTg6jDna` | 75618922342 | Outside allocation |
| Upgrade authority | `13XK1QBzZGXfVZ26CEseVVzGcV5LtfFt2q4eMVWAMDpc` | 650240 | Outside allocation |
| Initializer, creator and test metadata updater | `8CSrB86ydGTHuDPiRwY7RWEeXoCQiHATaM8J2raLXgwT` | 5445560 | Genesis holding empty |
| Participant one | `2XAtxmef4i5PpLQnQU3YwXuGyBCMqXZMkqiahQNte46k` | 2158680 | 275000000000 |
| Participant two | `639CLMpqiz3FS64xChfc5denTieVEASGZttGSyyY7DBC` | 650240 | 275000000000 |
| Team | `BJ6mQPnK3HzbCXMxvrxRYXcwbAqiT9inajuKueb8jwVZ` | 0 (absent) | 50000000000 |
| Marketing | `G9b71xFskjmo9ETsJ339icYhDvsNQXwz8R1zHBpxiXfN` | 0 (absent) | 50000000000 |

The historical 70 SOL protected floor leaves 5618922342 lamports above it
on the source account. **No budget is assumed.** Historical test destinations
confer no Mainnet designation.

## Loader and cost basis

A second finalized [account read](../tools/devnet_readback/check.py) at slot
**537843081** reproduced the same 30 fingerprints and balances. RPC
4.5.0 exposed these [Agave feature accounts](https://github.com/anza-xyz/agave/blob/v4.5.0/feature-set/src/lib.rs).

| Feature | Activated at slot | Consequence |
| --- | ---: | --- |
| SBPFv3 deployment and execution | 461808000 | The candidate targets `sbpfv3-solana-solana`. |
| SIMD-0433 | 528336000 | Loader V3 resizes ProgramData to the new ELF length plus 45 bytes. |
| SIMD-0500 | 528768000 | Existing SBPFv0 still runs. Deploying a new v0, v1 or v2 image is disabled. |

The SBPFv3 candidate has **224272 bytes** and SHA-256
`db1c1038f538340d399d2c713fdc122ceb341dc52aa88a72a69502199ccd7657`.
The proposed Buffer `9rXnU9eKhB8KvevABd8t9paa8z5Tbqbtuuye76qa7jNV`
(4WK base, seed `htfp-v2-db1c1038f538340d399d`, Loader V3 owner)
was absent, as were temporary wSOL PDAs for sequences 0 and 1.

| Account | Bytes | [RPC minimum in lamports](https://solana.com/developers/docs/rpc/http/getminimumbalanceforrentexemption) |
| --- | ---: | ---: |
| System account | 0 | 329600 |
| Temporary legacy wSOL | 165 | 754475 |
| Proposed Buffer | 224309 | 577925275 |
| ProgramData after upgrade | 224317 | 577945875 |
| ProgramData before upgrade | 237949 | 613048275 |

No extension is needed. The [Agave 4.5.0 upgrade handler](https://github.com/anza-xyz/agave/blob/v4.5.0/programs/bpf_loader/src/lib.rs#L514-L630)
would credit the spill address **1209410560 lamports** on success, including
the 577925275 Buffer deposit and 631485285 released from the existing
1209431160 ProgramData balance. This is a material release of existing test
funds. Explicit approval must cover that destination and the gross debit.
Reaching this forecast depends on the recorded rent, allocation, feature
gates and balances remaining current. A pre-SIMD-0433 simulator retains
237949 bytes and projects 1174308160 lamports to spill instead.

[Base fee quotes](https://solana.com/developers/docs/rpc/http/getfeeformessage)
at slots 537843084–85 were 5000, 10000 and 15000 lamports for one, two
and three signatures. The quote messages were empty legacy messages
without priority fees. [Ten actual packet shapes](HTFP-V2-QUALIFICATION.md)
were subsequently quoted at slots 537844400–537844417. A further finalized
read at **537844800** repeated the fingerprint, balance, gate and rent checks.
The SHA-256 of `readback/recheck.json` is
`3d3211d6439ad29ad49b96295cf38059c4aa91424725a91b072e3d870be77765`.
Requote each packet before any authorized execution.

## Mainnet preparation

The [Raydium CPMM catalog](https://api-v3.raydium.io/main/cpmm-config)
listed `D4FPEruKEHrG5TenZ2mpDGEfu1iUvTiqBxvpU8HLBvC2` at index 0,
trade 2500 ppm and creator 500 ppm. The listing matches the rates in the
[November evidence](../evidence/cpmm_fee_profile/README.md). Confirm the
creation switch, actual config, creator arrangement, BothToken mode,
programs and deployment bindings at a future launch review. The catalog
alone does not establish current on-chain eligibility. No Mainnet RPC,
signing, simulation, deployment or write occurred in this readback.

## Reproduction

Use Python 3.12 with the existing solders 0.26.0 environment, from the
candidate root. Local paths are relative to the qualification workspace.
The first command reads public endpoints and creates a new file.
The next two commands work offline.

```sh
export NO_DNA=1 PYTHONDONTWRITEBYTECODE=1
python3 -B tools/devnet_readback/check.py --capture ../readback/fresh.json --elf ../devnet-v3.so
python3 -B tools/devnet_readback/check.py --offline ../readback/devnet-v3.json --elf ../devnet-v3.so
python3 -B tools/devnet_readback/check.py --offline ../readback/accounts.json
```

The second snapshot `devnet-v3.json` has SHA-256
`0ef4f67ea4657f7c4867e90309935d3cf5e796e35fe84f20f6d89f25ac2d1a4b`.
The retained `devnet-v3-quotes.json` has SHA-256
`09b49d9127e5791ff6d7d07f6acf970c010fed4de343cf80c04eae5f62380b57`.
The first snapshot predates the candidate and omits the three feature
accounts and Buffer proposal. Check the ELF digest against independent
builds even when its embedded release markers and target match.
