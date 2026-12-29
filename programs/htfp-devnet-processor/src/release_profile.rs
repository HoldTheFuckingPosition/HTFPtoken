//! Fixed-width records generated from validated typed data. No input is Rust source.
use super::{bumps, ProgramError, ProgramResult, Pubkey};

const GENESIS_SIZE: usize = 559;
const MARKET_SIZE: usize = 1282;
const INPUT: &[u8; GENESIS_SIZE + MARKET_SIZE + 32] =
    include_bytes!(concat!(env!("OUT_DIR"), "/release.bin"));

const fn field<const N: usize>(offset: usize) -> [u8; N] {
    let mut value = [0; N];
    let mut i = 0;
    while i < N {
        value[i] = INPUT[offset + i];
        i += 1;
    }
    value
}

pub const PREIMAGE: [u8; GENESIS_SIZE] = field(0);
pub const PROCESSING_PREIMAGE: [u8; MARKET_SIZE] = field(GENESIS_SIZE);
pub const PROCESSING_COMMITMENT: [u8; 32] = field(GENESIS_SIZE + MARKET_SIZE);
pub const COMMITMENT: [u8; 32] = field(GENESIS_SIZE + 18);
pub const CONFIG_HASH: [u8; 32] = field(GENESIS_SIZE + 1048);
pub const INLINE_METADATA_HASH: [u8; 32] = field(454);
pub const OPEN_TIME: u64 = u64::from_le_bytes(field(551));
pub const CREATION_EPOCH: u64 = u64::from_le_bytes(field(404));
pub const SCHEDULING_EPOCH: u64 = u64::from_le_bytes(field(412));
pub const BOOTSTRAP_EPOCH: u64 = SCHEDULING_EPOCH;
pub const ACTIVATION_EPOCH: u64 = u64::from_le_bytes(field(420));
pub const ACTIVE_EPOCH: u64 = u64::from_le_bytes(field(GENESIS_SIZE + 1266));
pub const ACTIVE_BPS: u64 = 800;
pub const TRADE_PPM: u64 = 2500;
pub const CREATOR_PPM: u64 = 500;
pub const PROTOCOL_PPM: u64 = u64::from_le_bytes(field(GENESIS_SIZE + 1160));
pub const FUND_PPM: u64 = u64::from_le_bytes(field(GENESIS_SIZE + 1168));
pub const POOL_DISCRIMINATOR: [u8; 8] = [247,237,227,245,215,195,222,70];
pub const OBS_DISCRIMINATOR: [u8; 8] = [122,174,197,53,129,9,165,132];
pub const SWAP_DISCRIMINATOR: [u8; 8] = [143,190,90,218,196,30,51,222];

macro_rules! identities {
    ($($name:ident = $index:literal),+ $(,)?) => {
        $(pub const $name: Pubkey = Pubkey::new_from_array(field(GENESIS_SIZE + 52 + $index * 32));)+
        pub const ORDERED_KEYS: [Pubkey; 25] = [$($name),+];
    };
}
identities! {
    PROGRAM = 0, MINT = 1, TOKEN2022 = 2, SYSTEM = 3, RESERVE = 4,
    INITIALIZER = 5, GENESIS_HOLDING = 6, GENESIS_OWNER = 7, CONFIG = 8,
    INVENTORY = 9, TAX_AUTHORITY = 10, CUSTODY = 11, AMM = 12, AMM_CONFIG = 13,
    LEGACY_TOKEN = 14, WSOL_MINT = 15, INSTRUCTIONS_SYSVAR = 16, AMM_AUTHORITY = 17,
    POOL = 18, LP_MINT = 19, VAULT_WSOL = 20, VAULT_HTFP = 21, OBSERVATION = 22,
    VOLUME = 23, SETTLE_AUTHORITY = 24,
}

pub(super) fn verify_genesis() -> ProgramResult {
    check!(&PREIMAGE[..16] == b"HTFP_META_PRD_V2" && PREIMAGE[16..20] == [2, 0, 5, 1], 7016);
    check!(PREIMAGE[449..454] == bumps()? && INITIALIZER == GENESIS_OWNER, 7016);
    check!(PROGRAM == solana_program::pubkey!("CseQKCWvi4EA2o3oa11Age4p4xKWSLuzjWCzitASrPJu")
        && RESERVE == solana_program::pubkey!("33S4fefxDJ9Bz6KmHns37uvwcWSPQnsEyopAZ6YtJpdo")
        && TOKEN2022 == solana_program::pubkey!("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
        && SYSTEM == solana_program::system_program::id(), 7016);
    let ata = solana_program::pubkey!("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL");
    let (holding, _) = Pubkey::find_program_address(
        &[GENESIS_OWNER.as_ref(), TOKEN2022.as_ref(), MINT.as_ref()], &ata,
    );
    check!(GENESIS_HOLDING == holding && MINT > WSOL_MINT, 7016);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn release_binds_d33_and_the_scheduling_epoch() {
        assert_eq!(crate::verify_profile(&PROGRAM), Ok(()));
        assert_eq!(crate::assert_bootstrap_epoch(SCHEDULING_EPOCH), Ok(()));
        assert!(crate::assert_bootstrap_epoch(ACTIVATION_EPOCH).is_err());
        assert_eq!(ACTIVATION_EPOCH, SCHEDULING_EPOCH + 2);
        assert_eq!((TRADE_PPM, CREATOR_PPM), (2500, 500));
        assert!(crate::metadata_mint::bootstrap(
            include_bytes!("../../../tests/production_volume/fixtures/mint-e1216.bin")
        ).is_err());
    }
}
