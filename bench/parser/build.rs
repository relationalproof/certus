// Keep the Rust baseline mechanically tied to the Rattle implementation.
use std::{env, fs, path::PathBuf};

fn main() {
    let path = "../../html/src/lib.rt";
    println!("cargo:rerun-if-changed={path}");
    let source = fs::read_to_string(path).unwrap();
    let body = source
        .lines()
        .filter(|line| {
            let s = line.trim_start();
            !s.starts_with("prove! ")
                && !s.starts_with("#![")
                && !s.starts_with("requires ")
                && !s.starts_with("ensures ")
        })
        .collect::<Vec<_>>()
        .join("\n");
    fs::write(
        PathBuf::from(env::var_os("OUT_DIR").unwrap()).join("html.rs"),
        body,
    )
    .unwrap();
}
