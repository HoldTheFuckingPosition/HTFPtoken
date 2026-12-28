# HTFP program source

- [`htfp-testnet/`](htfp-testnet/) contains the deployed Testnet token/vault source for initialization, permissionless recovery and holder redemption.
- [`htfp-devnet-processor/`](htfp-devnet-processor/) contains the isolated Devnet V2 upgrade candidate and a separate local 2,500/500 ppm test build. [Deployment history](../docs/HTFP-SOURCE-HISTORY.md) distinguishes both from the installed V1 and V2 revisions.
- [`htfp-both/`](htfp-both/) contains the older local development candidate with a synthetic BothToken profile.

Token-2022, Raydium CPMM, Raydium Burn & Earn, System and SPL Token are external Solana programs. Their roles and interactions are shown in the [project overview](../README.md).

Monetary entry points require the corresponding build profile. Production identities, configuration and final integration remain pending.
