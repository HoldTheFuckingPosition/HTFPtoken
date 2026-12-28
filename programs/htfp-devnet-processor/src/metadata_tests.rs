use super::*;
// The selected capture and expected epoch follow the build, never a parsed mint field.
const E1208: &[u8; 459] = include_bytes!("../../../tests/production_volume/fixtures/mint-e1208.bin");
const E1216: &[u8; 459] = include_bytes!("../../../tests/production_volume/fixtures/mint-e1216.bin");
const ISOLATED: bool = cfg!(all(feature = "production-volume-policy", not(feature = "local-test-market")));
const CAPTURED_MINT: &[u8; 459] = if ISOLATED { E1216 } else { E1208 };
const ISSUED: u64 = 10_000_000_000_000_000_000;

#[test]
fn bootstrap_accepts_only_the_selected_capture() {
    let (own_epoch, other_epoch, other) = if ISOLATED {
        (1216, 1208, E1208)
    } else {
        (1208, 1216, E1216)
    };
    assert_eq!(crate::verify_profile(&crate::PROGRAM), Ok(()));
    assert_eq!(crate::assert_bootstrap_epoch(own_epoch), Ok(()));
    assert_eq!(crate::assert_bootstrap_epoch(other_epoch), Err(fail(7016)));
    assert_eq!(bootstrap(CAPTURED_MINT), Ok(()));
    assert_eq!(ongoing(CAPTURED_MINT), Ok((ISSUED, 0)));
    assert_eq!(bootstrap(other), Err(fail(7016)));
    assert_eq!(ongoing(other), Err(fail(7016)));
}

#[test]
fn ongoing_allows_post_issuance_supply_and_withholding() {
    // Synthetic ongoing state. Initialization checks the initial supply separately.
    let mut current = *CAPTURED_MINT;
    current[36..44].copy_from_slice(&(ISSUED - 3).to_le_bytes());
    current[234..242].copy_from_slice(&2u64.to_le_bytes());
    assert_eq!(ongoing(&current), Ok((ISSUED - 3, 2)));
}

#[test]
fn rich_metadata_economic_header_and_cosmetic_mutability() {
    let original=CAPTURED_MINT.to_vec();
    let mut changed=original.clone();changed[350..382].fill(0x42);changed[414..].fill(0xff);
    assert_eq!(ongoing(&changed),Ok((ISSUED,0)));assert_eq!(bootstrap(&changed),Err(fail(7016)));
    let mut grown=original.clone();grown[348..350].copy_from_slice(&1133u16.to_le_bytes());grown.extend_from_slice(&[0x5a;1024]);
    assert_eq!(ongoing(&grown),Ok((ISSUED,0)));assert_eq!(bootstrap(&grown),Err(fail(7016)));
    let mut inactive=original.clone();inactive[4..36].fill(0xff);inactive[50..82].fill(0xfe);
    assert_eq!(ongoing(&inactive),Ok((ISSUED,0)));assert_eq!(bootstrap(&inactive),Ok(()));
    for offset in [0usize,46,170,202,242,250,258,260,268,276,282,314,382] {
        let mut bad=original.clone();bad[offset]^=1;
        assert_eq!(ongoing(&bad),Err(fail(7016)),"economic offset{offset}");
    }
    let mut supply=original.clone();supply[36..44].copy_from_slice(&u64::MAX.to_le_bytes());assert_eq!(ongoing(&supply),Err(fail(7016)));
    let mut wrong_tag=original.clone();wrong_tag[166..168].copy_from_slice(&2u16.to_le_bytes());assert_eq!(ongoing(&wrong_tag),Err(fail(7004)));
    let mut wrong_mint=original.clone();wrong_mint[382..414].fill(0);assert_eq!(ongoing(&wrong_mint),Err(fail(7016)));
}
