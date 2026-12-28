# HTFP V2 swap compatibility review · 2026-12-28

## Scope and pre-change trace

The source of the isolated deployment is PR 2 (85520a5c), descended from
PR 1 (ac9980a1). The November 24 E1216 receipts supersede the pre-mint
installation summary. D48 supersedes the earlier D14 bucket for V2 only.
The signed-off production-intent rate is 2,500/500 ppm, Devnet V2 uses
2,500/2,500 ppm. Neither is a production deployment. Historical V1 artifacts
must be reproduced from their original revision.

* The program dispatch verifies its genesis commitment and
  verify_binding_data authenticates the 1,282-byte release preimage, 25
  ordered identities, rate tuple, snapshot digest and D48 policy. volume
  authenticates the PDA, owner, 89-byte layout, header, reserved bytes and
  original commitment at 11..43. This commitment identifies the historical
  market and release inputs. It does not encode the processor's implementation.
  Keep both original commitments. No migration or initializer is needed.
* Process requires 22 distinct roles. Config and Inventory authenticate the
  program's bookkeeping. The inventory guard and instructions sysvar bind
  the sequence-based temporary account and terminal top-level Finalize.
  Finalize validates the nonce, clears the guard and returns Volume to idle.
  Multiple calls re-read balances. An error anywhere rolls back all legs
  apart from the transaction fee.
* The System payer advances only the temporary rent gap. The canonical
  tax PDA authorizes the checked burn and is the only HTFP signer passed
  to the pinned CPMM. Its writable CPI accounts are pool, observation, tax
  custody, temporary wSOL and the two vaults. Mints, AmmConfig, token
  programs and AMM authority are read-only there. The reserve, payer,
  settlement signer, HTFP records and LP position are outside that CPI.
  The settle PDA authorizes the legacy close to the reserve. Only the
  reserve PDA returns the rent advance and restores any prefunding.
  No CPI return-data value is used.
* effective subtracts both sides' protocol, fund and creator liabilities
  from recorded token balances. quote uses these values, gross sale, Clock
  epoch and pinned rates. Neither rolling prices nor creation settings
  enter D48, the quote or redemption. Burn and sale must match fresh mint,
  custody, vault and withheld balances. Check native backing, close, refund
  and restored prefunding before advancing sequence and subtracting Q.
  A current execution-bank quote offers no pre-signature price guarantee.
* Previously pool_validate checked a complete configuration digest twice,
  followed by a third full comparison, an exact epoch write and a byte
  prediction of the observation ring, including its 15-second interval.
  These can reject financially identical settlements.

## Compatibility rule for V2

The [upstream layout](https://github.com/raydium-io/raydium-cp-swap/tree/3d69122790e97cd6aff24e8ba95940793773f58c/programs/cp-swap/src)
is identical under programs/cp-swap/src at 4de13496fb3d80a69265cc9765f497f13a877908.
See states/config.rs, pool.rs and oracle.rs, instructions/admin/update_config.rs
(parameters 5 and 6) and instructions/swap_base_input.rs. This source comparison
does not establish the build provenance of an external program.

* For the existing bound pool only, restore the historical creation switch
  (offset 9, valid bool) and creation price (36..44, any u64) **in the hash
  input only**. Both original 236-byte snapshots used false and 150,000,000.
  Match CONFIG_HASH, then require the actual full config digest to remain
  unchanged across CPI. This retains type, bump, index, trade, protocol and
  fund rates, both fee owners, creator rate and collection share, and padding.
  Fee-owner and collection changes affect rights. Internal trade splits affect
  liabilities. Unknown config bytes still fail closed. Creator-specific share
  overrides are external at collection time and absent from the swap accounts.
* For the 637-byte pool retain exact keys, authority bump, decimals, BothToken
  and enabled creator fees. Preserve swap permission and opening time, LP
  supply, flags, padding and all six liabilities across settlement, except
  the three exact input-side increases. Do not prescribe recent_epoch
  (381..389), an internal update marker. The AMM remains able to refuse.
* For the 4,075-byte observation account retain the pinned address, owner,
  non-executable status, type, bool, bounded index and pool link before and
  after. The rolling entries, timestamp, cadence and internal padding are
  opaque. The swap writes this history after computing amounts. HTFP uses
  no oracle, historical price or TWAP. Pool and observation native balances
  must not change.
* Unknown critical layouts, economic changes, failed transfers and abnormal
  settlement must reject Process. Recover, Redeem and reserve operations
  have no live Raydium account dependency. Any additional relaxation of fee
  recipients, fee shares, rates, unknown layout fields or policy remains
  OPEN and requires separate review. No bypass or privileged fallback.
