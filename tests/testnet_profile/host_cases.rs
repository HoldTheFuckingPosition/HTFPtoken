// H001..H056 from the independent frozen Testnet corpus. See README for the digest.
use solana_program::{account_info::AccountInfo, program_error::ProgramError, pubkey::Pubkey};

const BASE: &[u8; 459] = include_bytes!("H001.bin");
const OTHER: [u8; 32] = [
    39, 129, 23, 252, 20, 76, 114, 52, 15, 103, 208, 242, 49, 110, 131, 134, 206, 255, 191, 43,
    36, 40, 201, 197, 31, 239, 124, 89, 127, 29, 66, 110,
];
const ISSUED: u64 = 10_000_000_000_000_000_000;

fn input(id: u8) -> Vec<u8> {
    let (header, fee, pointer, metadata) = (
        &BASE[..166], &BASE[166..278], &BASE[278..346], &BASE[346..],
    );
    let issuer = &BASE[350..382];
    let mut raw = BASE.to_vec();
    match id {
        1 | 7 | 9..=11 => (),
        2 => raw = [header, fee, metadata, pointer].concat(),
        3 => raw = [header, pointer, fee, metadata].concat(),
        4 => raw = [header, pointer, metadata, fee].concat(),
        5 => raw = [header, metadata, fee, pointer].concat(),
        6 | 8 => raw = [header, metadata, pointer, fee].concat(),
        12 => raw[44] = 8,
        13 => raw[45] = 2,
        14 => raw[0] = 2,
        15 => {
            raw[4..36].copy_from_slice(issuer);
            raw[50..82].copy_from_slice(issuer);
        }
        16 | 17 => {
            let at = if id == 16 { 0 } else { 46 };
            raw[at] = 1;
            raw[at + 4..at + 36].copy_from_slice(issuer);
        }
        18 => raw[82] = 1,
        19 => raw[165] = 2,
        20 => raw.truncate(81),
        21 => raw.truncate(429),
        22 => raw.push(0),
        23 => raw[346] = 20,
        24 => raw[278] = 1,
        25 => raw[168] = 107,
        26 => raw.truncate(458),
        27 => raw = [header, &[19, 0, 200, 0], &metadata[4..], &[0; 91], fee, &pointer[..2]].concat(),
        28 => raw[348] = 79,
        29 => raw[170..202].copy_from_slice(issuer),
        30 => raw[202..234].copy_from_slice(&OTHER),
        31 => raw[242..250].copy_from_slice(&1085u64.to_le_bytes()),
        32 => raw[260..268].copy_from_slice(&1085u64.to_le_bytes()),
        33 => raw[276..278].copy_from_slice(&801u16.to_le_bytes()),
        34 => raw[268..276].copy_from_slice(&(u64::MAX - 1).to_le_bytes()),
        35 => raw[36..44].copy_from_slice(&(ISSUED + 1).to_le_bytes()),
        36 => raw[234..242].copy_from_slice(&(ISSUED + 1).to_le_bytes()),
        37 => raw[282..314].copy_from_slice(issuer),
        38 => raw[314..346].copy_from_slice(&OTHER),
        39 => raw[382..414].copy_from_slice(&OTHER),
        40 => raw[350..382].copy_from_slice(&OTHER),
        41 => raw[418] = 83,
        42 => raw[418] = 255,
        43 | 47 => {
            raw[350..382].fill(0);
            raw[418] = 255;
            raw[455..459].fill(255);
        }
        44..=46 => {
            let n = if id == 44 { 80 } else { u16::MAX };
            raw[348..350].copy_from_slice(&n.to_le_bytes());
            raw.truncate(414);
            raw.resize(350 + usize::from(n) + usize::from(id == 46), 0);
        }
        48 => raw[234] = 1,
        49 => raw[36..44].copy_from_slice(&(ISSUED - 1).to_le_bytes()),
        50 | 51 => {
            raw[36..44].fill(0);
            raw[234] = u8::from(id == 51);
        }
        52 => raw[280] = 63,
        53 => raw[258] = 1,
        54 => raw[250..258].copy_from_slice(&(u64::MAX - 1).to_le_bytes()),
        55 => raw[350..382].fill(0),
        56 => {
            raw[348] = 110;
            raw[443] = 5;
            raw.insert(451, b'L');
        }
        _ => unreachable!(),
    }
    raw
}

#[test]
fn testnet_profile_frozen_56() {
    let mut corpus = Vec::new();
    for id in 1..=56 {
        let mut raw = input(id);
        corpus.extend_from_slice(&raw);
        let actual = match id {
            7 | 8 | 40..=42 | 47..=49 | 55 | 56 => super::bootstrap(&raw).map(|()| (0, 0)),
            9..=11 => {
                let key = if id == 9 { Pubkey::from(OTHER) } else { Pubkey::new_from_array(BASE[382..414].try_into().unwrap()) };
                let owner = if id == 10 { Pubkey::default() } else { solana_program::pubkey!("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb") };
                let mut lamports = 0;
                let account = AccountInfo::new(&key, false, false, &mut lamports, &mut raw, &owner, id == 11, 0);
                crate::mint(&account).map(|m| (m.supply, m.withheld))
            }
            _ => super::ongoing(&raw),
        };
        let expected = match id {
            1..=6 | 15 | 43..=45 => Ok((ISSUED, 0)),
            7 | 8 | 48..=50 => Ok((0, 0)),
            9..=11 => Err(ProgramError::Custom(7001)),
            12..=14 | 18..=20 | 26 | 27 => Err(ProgramError::Custom(7002)),
            21..=25 | 28 | 46 | 52 => Err(ProgramError::Custom(7004)),
            16 | 17 | 29..=42 | 47 | 51 | 53..=56 => Err(ProgramError::Custom(7016)),
            _ => unreachable!(),
        };
        assert_eq!(actual, expected, "H{id:03}");
    }
    // SHA-256 over all original, unmodified H001.bin..H056.bin in order.
    assert_eq!(crate::hash(&corpus).to_bytes(), [
        0xd0, 0x97, 0xae, 0xd0, 0x76, 0xd0, 0x1b, 0x6f, 0x96, 0x4e, 0xf5, 0xa8, 0x40, 0x2f, 0xe6, 0x25,
        0xbc, 0xc1, 0xe2, 0xb2, 0x18, 0xe9, 0x47, 0xd7, 0x66, 0x14, 0xfc, 0xc7, 0x0e, 0xfe, 0x79, 0xee,
    ]);
}
