// Independent pre-product HOST_SUPPLEMENT V001..V013 / D001..D003 literals.
use solana_program::program_error::ProgramError;
#[cfg(feature="testnet-metadata")]
use solana_program::{account_info::AccountInfo,pubkey::Pubkey};
#[cfg(feature="testnet-metadata")]
#[test]
fn testnet_profile_frozen_13() {
    assert_eq!(crate::verify_profile(&crate::PROGRAM),Ok(()),"V001");
    assert_eq!(crate::verify_profile(&crate::SYSTEM),Err(ProgramError::Custom(7001)),"V002");
    assert_eq!(crate::assert_bootstrap_epoch(1084),Ok(()),"V003");
    assert_eq!(crate::assert_bootstrap_epoch(1083),Err(ProgramError::Custom(7016)),"V004");
    assert_eq!(crate::assert_bootstrap_epoch(1085),Err(ProgramError::Custom(7016)),"V005");
    assert_eq!(crate::process_instruction(&crate::PROGRAM,&[],b"HTFP\x01\x06\0"),Err(ProgramError::Custom(7000)),"V006");
    let k=Pubkey::new_from_array([39,129,23,252,20,76,114,52,15,103,208,242,49,110,131,134,206,255,191,43,36,40,201,197,31,239,124,89,127,29,66,110]);
    let owner=crate::SYSTEM;let mut lamports=0;let mut data=[];
    let ai=AccountInfo::new(&k,false,false,&mut lamports,&mut data,&owner,false,0);
    assert_eq!(crate::process_instruction(&crate::PROGRAM,&[ai],b"HTFP\x01\x06"),Err(ProgramError::Custom(7000)),"V007");
    for (id,tag) in [("V008",3),("V009",4),("V010",5)] {
        assert_eq!(crate::process_instruction(&crate::PROGRAM,&[],&[72,84,70,80,1,tag]),Err(ProgramError::Custom(7015)),"{}",id);
    }
    assert_eq!(crate::process_instruction(&crate::PROGRAM,&[],b"HTFP\x01\x07"),Err(ProgramError::Custom(7000)),"V011");
    assert_eq!(crate::process_instruction(&crate::PROGRAM,&[],b"\0TFP\x01\x06"),Err(ProgramError::Custom(7000)),"V012");
    // V013 certifies fixed compiled constants, not a mutable profile admission API.
    assert_eq!(&crate::PREIMAGE,include_bytes!("PREIMAGE.bin"),"V013 preimage");
    let expected_commitment:[u8;32]=[231, 103, 87, 221, 142, 221, 69, 120, 48, 6, 56, 154, 178, 169, 242, 138, 88, 167, 175, 36, 253, 26, 76, 103, 203, 93, 187, 240, 121, 133, 55, 216];
    assert_eq!(crate::COMMITMENT,expected_commitment,"V013 commitment");
    assert_eq!(crate::hash(&crate::PREIMAGE).to_bytes(),expected_commitment,"V013 SHA256");
    let keys=[crate::PROGRAM,crate::MINT,crate::TOKEN2022,crate::SYSTEM,crate::RESERVE,crate::INITIALIZER,crate::GENESIS_HOLDING,crate::GENESIS_OWNER,crate::CONFIG,crate::INVENTORY,crate::TAX_AUTHORITY,crate::CUSTODY];
    let expected:[[u8;32];12]=[[176, 105, 227, 29, 253, 33, 8, 177, 205, 54, 128, 41, 188, 236, 115, 132, 148, 93, 129, 133, 145, 95, 129, 137, 60, 189, 28, 87, 15, 124, 72, 62], [12, 169, 9, 77, 39, 250, 12, 43, 137, 206, 61, 213, 217, 105, 16, 157, 102, 146, 226, 185, 66, 26, 23, 179, 69, 106, 65, 215, 32, 79, 16, 198], [6, 221, 246, 225, 238, 117, 143, 222, 24, 66, 93, 188, 228, 108, 205, 218, 182, 26, 252, 77, 131, 185, 13, 39, 254, 189, 249, 40, 216, 161, 139, 252], [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], [30, 86, 223, 225, 159, 61, 247, 238, 114, 7, 40, 26, 100, 224, 223, 129, 130, 136, 17, 204, 34, 147, 199, 237, 182, 110, 204, 122, 176, 49, 45, 106], [52, 21, 183, 233, 223, 171, 124, 108, 165, 8, 40, 73, 42, 119, 76, 0, 154, 1, 219, 15, 117, 222, 66, 193, 132, 190, 246, 143, 108, 90, 143, 67], [253, 97, 128, 132, 179, 65, 189, 211, 85, 148, 177, 177, 223, 211, 86, 206, 187, 158, 111, 90, 139, 227, 240, 137, 86, 27, 43, 15, 230, 21, 87, 220], [52, 21, 183, 233, 223, 171, 124, 108, 165, 8, 40, 73, 42, 119, 76, 0, 154, 1, 219, 15, 117, 222, 66, 193, 132, 190, 246, 143, 108, 90, 143, 67], [255, 253, 244, 67, 199, 106, 127, 76, 141, 125, 116, 142, 217, 56, 195, 115, 157, 98, 98, 177, 144, 254, 37, 226, 212, 157, 239, 90, 199, 167, 16, 198], [201, 45, 22, 69, 76, 41, 118, 27, 72, 68, 70, 217, 208, 124, 75, 61, 88, 246, 18, 45, 33, 201, 161, 5, 124, 22, 254, 169, 95, 103, 229, 251], [130, 62, 67, 4, 210, 204, 170, 199, 231, 251, 141, 64, 120, 249, 77, 194, 49, 44, 247, 160, 109, 226, 252, 221, 14, 147, 110, 120, 128, 174, 122, 154], [244, 186, 135, 29, 30, 220, 196, 180, 79, 78, 16, 24, 109, 198, 107, 127, 217, 17, 206, 93, 148, 244, 199, 142, 162, 26, 66, 188, 237, 141, 59, 157]];
    for (i,key) in keys.iter().enumerate(){assert_eq!(key.to_bytes(),expected[i],"V013 key{}",i);}
    assert_eq!(crate::bumps(),Ok([255,254,255,253,255]),"V013 canonical bumps");
    let expected_pd_as=[crate::CONFIG,crate::INVENTORY,crate::TAX_AUTHORITY,crate::CUSTODY];
    for (i,domain) in crate::DOMAINS.iter().enumerate() {
        let (p,b)=Pubkey::find_program_address(&[domain,crate::MINT.as_ref()],&crate::PROGRAM);
        assert_eq!(p,expected_pd_as[i],"V013 PDA{}",i);assert_eq!(b,[255,254,255,253][i],"V013 bump{}",i);
    }
    assert_eq!(Pubkey::find_program_address(&[b"sol-vault"],&crate::PROGRAM),(crate::RESERVE,255),"V013 reserve");
    assert_eq!(Pubkey::create_with_seed(&crate::INITIALIZER,"htfp-testnet-mint-v1",&crate::TOKEN2022),Ok(crate::MINT),"V013 mint seed");
    assert_eq!(Pubkey::create_with_seed(&crate::INITIALIZER,"htfp-testnet-holding-v1",&crate::TOKEN2022),Ok(crate::GENESIS_HOLDING),"V013 holding seed");
    println!("HTFP_TESTNET_PROFILE enabled_supplement_cases=13 successes=3 rejections=10");
}
#[cfg(not(feature="testnet-metadata"))]
#[test]
fn testnet_profile_default_3() {
    for (id,tag) in [("D001",0),("D002",6),("D003",3)] {
        assert_eq!(crate::process_instruction(&crate::PROGRAM,&[],&[72,84,70,80,1,tag]),Err(ProgramError::Custom(7015)),"{}",id);
    }
    println!("HTFP_TESTNET_PROFILE default_cases=3 rejections=3");
}
