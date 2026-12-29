//! Typed release inputs only. Never include a generated or user-supplied Rust file.
use std::{env, path::PathBuf, process::Command};

fn input(name: &str) -> PathBuf {
    let path = PathBuf::from(env::var_os(name).unwrap_or_else(|| panic!("missing {name}")));
    assert!(path.is_absolute() && path.is_file(), "{name} must be an absolute regular file");
    let text = path.to_str().expect("expected UTF-8 input path");
    assert!(!text.contains(['\n', '\r']), "invalid path");
    println!("cargo:rerun-if-changed={text}");
    path
}

fn main() {
    const VARS: [&str; 3] = ["HTFP_RELEASE_INPUT", "HTFP_RELEASE_BINDINGS", "HTFP_RELEASE_REVIEWED_SHA256"];
    for var in VARS.into_iter().chain(["HTFP_PRODUCTION_POLICY_PROFILE", "PYTHONPATH", "PATH"]) {
        println!("cargo:rerun-if-env-changed={var}");
    }
    if env::var_os("CARGO_FEATURE_RELEASE_PROFILE").is_none() {
        assert!(VARS.iter().all(|v| env::var_os(v).is_none()), "release inputs on a pilot");
        return;
    }
    for key in ["HTFP_PRODUCTION_POLICY_PROFILE", "CARGO_FEATURE_LOCAL_TEST_MARKET",
                "CARGO_FEATURE_DEVNET_TAX_PROCESSOR"] {
        assert!(env::var_os(key).is_none(), "mixed release and pilot inputs");
    }
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
    let tools = root.join("tools/htfp_launch_manifest");
    for name in ["__init__.py", "release.py", "LOCAL_RELEASE.json", "checker.py", "policy.py", "opening.py"] {
        println!("cargo:rerun-if-changed={}", tools.join(name).display());
    }
    let dest = PathBuf::from(env::var_os("OUT_DIR").unwrap()).join("release.bin");
    let mut verify = Command::new("python3");
    verify.current_dir(root).args(["-B", "-m", "tools.htfp_launch_manifest.release"])
        .arg(input(VARS[0])).arg("--check").arg(input(VARS[1]));
    if let Some(reviewed) = env::var_os(VARS[2]) {
        verify.arg("--reviewed-sha256").arg(reviewed);
    }
    let output = verify.arg("--binary-stdout").output().expect("run release gate");
    assert!(output.status.success() && output.stdout.len() == 1873, "invalid release binding: {}",
            String::from_utf8_lossy(&output.stderr));
    // Compile the actual checked bytes, independent of later input mutations.
    std::fs::write(dest, output.stdout).expect("write validated binding");
}
