//! Isolated SBF test double for ONE frozen 2,500/2,500 quote. Never deploy.
//! Keep the real token CPIs. Simulate a 30s ring interval and a deferred epoch marker.
use solana_program::{
    account_info::AccountInfo, clock::Clock, entrypoint, entrypoint::ProgramResult,
    instruction::{AccountMeta, Instruction}, program::invoke_signed, program_error::ProgramError,
    pubkey, pubkey::Pubkey, sysvar::Sysvar,
};
entrypoint!(run);

fn run(id: &Pubkey, a: &[AccountInfo], data: &[u8]) -> ProgramResult {
    let bad = ProgramError::InvalidArgument;
    if id != &pubkey!("DRaycpLY18LhpbydsBWbVJtxpNv9oXPgjRSfpF2bWpYb")
        || a.len() != 13 || data.len() != 24
        || data[8..16] != 5_000_000_000_000u64.to_le_bytes()
        || a[3].key != &pubkey!("9DVKa2Sd8kSrhaVLwzXowgQ5JNAeooxcDrqS8XqV8Zuf")
        || a[8].key != &pubkey!("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
        || a[9].key != &pubkey!("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
    {
        return Err(bad);
    }
    let seed = b"vault_and_lp_mint_auth_seed";
    let (auth, bump) = Pubkey::find_program_address(&[seed], id);
    if a[1].key != &auth || !a[0].is_signer {
        return Err(bad);
    }
    let mut pool = a[3].try_borrow_mut_data()?;
    if pool.len() != 637 || pool[72..104] != a[7].key.to_bytes() || pool[104..136] != a[6].key.to_bytes() {
        return Err(bad);
    }
    // The test input is the first sale on the untouched market.
    for (offset, value) in [(349, 1_380_000_000u64), (365, 460_000_000), (405, 11_500_000_000)] {
        pool[offset..offset+8].copy_from_slice(&value.to_le_bytes());
    }
    // Scenario selectors live only in synthetic observation padding.
    let scenario = *a[12].try_borrow_data()?.last().ok_or(ProgramError::InvalidArgument)?;
    match scenario {
        1 => pool[405] ^= 1, // wrong liability
        2 => pool[333] ^= 1, // LP rights
        3 => pool[40] ^= 1, // wrong creator
        _ => {}
    }
    drop(pool);
    for (src, mint, dst, owner, token, amount, decimals) in [
        (4, 10, 6, 0, 8, 5_000_000_000_000u64, 7), (7, 11, 5, 1, 9, 523, 9)
    ] {
        let mut transfer = vec![12];
        transfer.extend_from_slice(&amount.to_le_bytes());
        transfer.push(decimals);
        let ix = Instruction {
            program_id: *a[token].key, data: transfer,
            accounts: vec![AccountMeta::new(*a[src].key, false),
                AccountMeta::new_readonly(*a[mint].key, false),
                AccountMeta::new(*a[dst].key, false), AccountMeta::new_readonly(*a[owner].key, true)],
        };
        let signed: &[&[u8]] = &[seed, &[bump]];
        let infos = [src, mint, dst, owner, token].map(|i| a[i].clone());
        if owner == 1 { invoke_signed(&ix, &infos, &[signed])?; }
        else { invoke_signed(&ix, &infos, &[])?; }
    }
    let now = Clock::get()?.unix_timestamp as u64;
    let mut obs = a[12].try_borrow_mut_data()?;
    if obs.len() != 4075 || obs[8..11] != [1, 0, 0] || obs[43..51] != (now-20).to_le_bytes() {
        return Err(bad);
    }
    // At 20 s the 15 s implementation advances the ring. At 30 s it stays in cell zero.
    let x = 3_500_000_000_000_000_000u128;
    let y = 400_000_000u128;
    obs[51..67].copy_from_slice(&(((x << 32) / y) * 20).to_le_bytes());
    obs[67..83].copy_from_slice(&(((y << 32) / x) * 20).to_le_bytes());
    obs[4043..4051].copy_from_slice(&now.to_le_bytes());
    if scenario == 4 { obs[9] = 100; }
    if scenario == 5 { obs[11] ^= 1; }
    Ok(())
}
