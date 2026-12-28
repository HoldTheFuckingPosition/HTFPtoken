//! Stateless offline Agave SVM runner. No blockhash freshness or signature verification.
//! Only legacy transactions with default (all-zero) signatures are admitted.
use agave_feature_set::FeatureSet;
use agave_reserved_account_keys::ReservedAccountKeys;
use base64::{Engine, engine::general_purpose::STANDARD as B64};
use serde_json::{Map, Value, json};
use solana_account::{Account, AccountSharedData, ReadableAccount};
use solana_clock::{Clock, Slot};
use solana_compute_budget_instruction::instructions_processor::process_compute_budget_instructions;
use solana_fee_structure::FeeDetails;
use solana_program_runtime::{
    execution_budget::SVMTransactionExecutionBudget,
    loaded_programs::{BlockRelation, ForkGraph, ProgramRuntimeEnvironments},
    program_cache_entry::ProgramCacheEntry,
    solana_sbpf::program::BuiltinFunctionDefinition,
};
use solana_pubkey::Pubkey;
use solana_rent::Rent;
use solana_sdk_ids::{
    bpf_loader, bpf_loader_upgradeable, compute_budget, native_loader, system_program, sysvar,
};
use solana_svm::{
    account_loader::CheckedTransactionDetails,
    transaction_processing_result::ProcessedTransaction,
    transaction_processor::{
        ExecutionRecordingConfig, TransactionBatchProcessor, TransactionProcessingConfig,
        TransactionProcessingEnvironment,
    },
};
use solana_svm_callback::{InvokeContextCallback, TransactionProcessingCallback};
use solana_svm_transaction::svm_message::{SVMMessage, SVMStaticMessage};
use solana_transaction::{Transaction, sanitized::SanitizedTransaction};
use std::{
    cmp::Ordering,
    collections::HashMap,
    io::{self, BufRead, Write},
    sync::{Arc, RwLock},
};

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;

struct Linear;
impl ForkGraph for Linear {
    fn relationship(&self, a: Slot, b: Slot) -> BlockRelation {
        match a.cmp(&b) {
            Ordering::Less => BlockRelation::Ancestor,
            Ordering::Equal => BlockRelation::Equal,
            Ordering::Greater => BlockRelation::Descendant,
        }
    }
}

struct Snapshot(HashMap<Pubkey, AccountSharedData>);
impl InvokeContextCallback for Snapshot {}
impl TransactionProcessingCallback for Snapshot {
    fn get_account_shared_data(&self, key: &Pubkey) -> Option<(AccountSharedData, Slot)> {
        self.0.get(key).cloned().map(|a| (a, 0))
    }
}
impl Snapshot {
    fn decode(rows: &Value) -> Result<Self> {
        let mut accounts = HashMap::new();
        for (addr, row) in rows.as_object().ok_or("missing accounts")? {
            if row.is_null() {
                continue;
            }
            if row["data"][1] != "base64" {
                return Err("only base64 account data accepted".into());
            }
            let account = Account {
                data: B64.decode(row["data"][0].as_str().ok_or("missing account bytes")?)?,
                lamports: row["lamports"].as_u64().ok_or("invalid lamports")?,
                owner: row["owner"].as_str().ok_or("missing owner")?.parse()?,
                executable: row["executable"]
                    .as_bool()
                    .ok_or("missing executable flag")?,
                rent_epoch: row["rentEpoch"].as_u64().ok_or("invalid rentEpoch")?,
            };
            accounts.insert(addr.parse()?, AccountSharedData::from(account));
        }
        Ok(Self(accounts))
    }

    fn register(&mut self, processor: &TransactionBatchProcessor<Linear>) -> Result<()> {
        // Keep captured native accounts if present, otherwise provide SVM builtin descriptors.
        macro_rules! builtin {
            ($id:expr,$name:literal,$register:path) => {{
                let key = $id;
                let acct = self.0.entry(key).or_insert_with(|| {
                    AccountSharedData::from(Account {
                        lamports: 1,
                        data: $name.as_bytes().to_vec(),
                        owner: native_loader::id(),
                        executable: true,
                        rent_epoch: u64::MAX,
                    })
                });
                if !acct.executable() || *acct.owner() != native_loader::id() {
                    return Err(format!("invalid builtin account {key}").into());
                }
                processor.add_builtin(
                    key,
                    ProgramCacheEntry::new_builtin(0, acct.data().len(), $register),
                );
            }};
        }
        builtin!(
            system_program::id(),
            "system_program",
            solana_system_program::system_processor::Entrypoint::register
        );
        builtin!(
            bpf_loader::id(),
            "solana_bpf_loader_program",
            solana_bpf_loader_program::Entrypoint::register
        );
        builtin!(
            bpf_loader_upgradeable::id(),
            "solana_bpf_loader_upgradeable_program",
            solana_bpf_loader_program::Entrypoint::register
        );
        builtin!(
            compute_budget::id(),
            "compute_budget_program",
            solana_compute_budget_program::Entrypoint::register
        );
        Ok(())
    }

    fn save_change(&self, changed: &mut Map<String, Value>, key: &Pubkey, a: &AccountSharedData) {
        if a.lamports() == 0 {
            if self.0.contains_key(key) {
                changed.insert(key.to_string(), Value::Null);
            }
        } else if self.0.get(key) != Some(a) {
            changed.insert(key.to_string(),json!({
                "lamports":a.lamports(), "owner":a.owner().to_string(), "executable":a.executable(),
                "rentEpoch":a.rent_epoch(),"space":a.data().len(),"data":[B64.encode(a.data()),"base64"]
            }));
        }
    }
}

fn run(line: &str) -> Result<Value> {
    let request: Value = serde_json::from_str(line)?;
    let wire = B64.decode(request["tx"].as_str().ok_or("missing tx")?)?;
    if wire.len() > 1232 {
        return Err("legacy packet exceeds 1232 bytes".into());
    }
    let raw: Transaction = bincode::deserialize(&wire)?;
    if bincode::serialize(&raw)? != wire || raw.signatures.iter().any(|s| s.as_ref() != [0u8; 64]) {
        return Err("only a canonical unsigned legacy transaction is allowed".into());
    }
    let tx = SanitizedTransaction::try_from_legacy_transaction(
        raw,
        &ReservedAccountKeys::new_all_activated().active,
    )?;
    tx.get_account_locks(128)?;
    let mut snapshot = Snapshot::decode(&request["accounts"])?;
    let clock: Clock = bincode::deserialize(
        snapshot
            .0
            .get(&sysvar::clock::id())
            .ok_or("missing Clock")?
            .data(),
    )?;
    let rent: Rent = bincode::deserialize(
        snapshot
            .0
            .get(&sysvar::rent::id())
            .ok_or("missing Rent")?
            .data(),
    )?;
    let features = FeatureSet::all_enabled();
    let feature_set = features.runtime_features();
    let limits = process_compute_budget_instructions(tx.program_instructions_iter(), &features)?;
    let signatures = tx.num_transaction_signatures()
        + tx.num_ed25519_signatures()
        + tx.num_secp256k1_signatures()
        + tx.num_secp256r1_signatures();
    let fees = FeeDetails::new(signatures * 5000, limits.get_prioritization_fee());
    let budget = limits.get_compute_budget_and_limits(
        limits.loaded_accounts_bytes,
        fees,
        feature_set.raise_cpi_nesting_limit_to_8,
    );
    let checked = CheckedTransactionDetails::new(None, budget);
    let loader = solana_syscalls::create_program_runtime_environment(
        &feature_set,
        &SVMTransactionExecutionBudget::new_with_defaults(feature_set.raise_cpi_nesting_limit_to_8),
        false,
        false,
    )
    .map_err(|e| format!("runtime environment: {e:?}"))?;
    let graph = Arc::new(RwLock::new(Linear));
    let processor = TransactionBatchProcessor::new(
        clock.slot,
        clock.epoch,
        Arc::downgrade(&graph),
        Some(loader.clone()),
    );
    snapshot.register(&processor)?;
    processor.fill_missing_sysvar_cache_entries(&snapshot);
    let environment = TransactionProcessingEnvironment {
        blockhash: *tx.recent_blockhash(),
        blockhash_lamports_per_signature: 5000,
        alpenglow_migration_succeeded: true,
        epoch_total_stake: 0,
        feature_set,
        program_runtime_environments: ProgramRuntimeEnvironments::new(loader.clone(), loader),
        rent,
    };
    let config = TransactionProcessingConfig {
        recording_config: ExecutionRecordingConfig {
            enable_log_recording: true,
            ..Default::default()
        },
        ..Default::default()
    };
    let mut results = processor.load_and_execute_sanitized_transactions(
        &snapshot,
        std::slice::from_ref(&tx),
        vec![Ok(checked)],
        &environment,
        &config,
    );
    let result = results
        .processing_results
        .pop()
        .ok_or("no SVM result")?
        .map_err(|e| format!("unprocessed: {e:?}"))?;
    let mut changes = Map::new();
    let rollback = match &result {
        ProcessedTransaction::Executed(ex) if ex.was_successful() => {
            for (idx, (key, account)) in ex.loaded_transaction.accounts.iter().enumerate() {
                // Match Agave's commit filter for touched writable message accounts.
                if tx.is_writable(idx)
                    && ex.loaded_transaction.touched_flags[idx]
                    && (!tx.is_invoked(idx) || tx.is_instruction_account(idx))
                {
                    snapshot.save_change(&mut changes, key, account);
                }
            }
            None
        }
        ProcessedTransaction::Executed(ex) => Some(&ex.loaded_transaction.rollback_accounts),
        ProcessedTransaction::FeesOnly(ex) => Some(&ex.rollback_accounts),
    };
    if let Some(rows) = rollback {
        for (key, account) in rows {
            snapshot.save_change(&mut changes, key, account);
        }
    }
    let logs = result
        .execution_details()
        .and_then(|d| d.log_messages.as_deref())
        .unwrap_or_default();
    Ok(
        json!({"error":result.status().err().map(|e|format!("{e:?}")),
        "cu":result.executed_units(),"logs":logs,"fee":result.fee_details().total_fee(),"accounts":changes}),
    )
}

fn main() -> io::Result<()> {
    for line in io::stdin().lock().lines() {
        let reply = run(&line?).unwrap_or_else(|e| {
            json!({
                "error":format!("runner: {e}"), "cu":0, "logs":[], "fee":0, "accounts":{}
            })
        });
        println!("{reply}");
        io::stdout().flush()?;
    }
    Ok(())
}
