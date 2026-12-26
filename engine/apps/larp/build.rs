//! Exports the two data symbols the D3D12 loader reads to pick the Agility
//! SDK's runtime (`src/agility.rs`), and names the build.

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    if std::env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("msvc") {
        println!("cargo:rustc-link-arg-bins=/EXPORT:D3D12SDKVersion,DATA");
        println!("cargo:rustc-link-arg-bins=/EXPORT:D3D12SDKPath,DATA");
    }
    // `BUILD_ID` in `main.rs`: the commit a package is built from, `dev` otherwise.
    println!("cargo:rerun-if-env-changed=TUX_BUILD_ID");
    let id = std::env::var("TUX_BUILD_ID").ok().filter(|v| !v.is_empty());
    println!("cargo:rustc-env=TUX_BUILD_ID={}", id.as_deref().unwrap_or("dev"));
}
