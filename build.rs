// Windows: embed the icon and declare DPI and long path awareness. The app
// runs as the user. An administrator helper handles SCSI pass-through to
// the download-mode disk (see src/windows_helper.rs).
fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=windows/tugboat-flasher.ico");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows") {
        return;
    }
    let manifest = || {
        use embed_manifest::manifest::{DpiAwareness, ExecutionLevel, Setting};
        embed_manifest::new_manifest("Tugboat Flasher")
            .requested_execution_level(ExecutionLevel::AsInvoker)
            .long_path_aware(Setting::Enabled)
            .dpi_awareness(DpiAwareness::PerMonitorV2)
    };
    // Inline RC strings add a space before the UTF-8 BOM with windres,
    // so Windows rejects the entire manifest. Embed the XML verbatim.
    let xml = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap()).join("tugboat-flasher.manifest");
    std::fs::write(&xml, manifest().to_string()).expect("writing the Windows manifest");
    let mut res = winresource::WindowsResource::new();
    res.set_icon("windows/tugboat-flasher.ico")
        .set_manifest_file(xml.to_str().unwrap())
        .set("FileDescription", "Tugboat Flasher")
        .set("ProductName", "Tugboat Flasher")
        // who made it and what the file is called: antivirus heuristics score a
        // nearly empty version resource as suspicious
        .set("CompanyName", "Tugboat, from M-Flasher by Julius Vitkauskas")
        .set("LegalCopyright", "Copyright (c) 2026 Julius Vitkauskas, MIT License")
        .set("OriginalFilename", "tugboat-flasher.exe")
        .set("InternalName", "tugboat-flasher")
        .set("Comments", "https://github.com/tugboat-synth/tugboat-flasher");
    if let Err(e) = res.compile() {
        // the release builds (MSVC) need both; a cross-build without a resource
        // compiler (windres) gets the manifest alone
        if std::env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("msvc") {
            panic!("compiling the Windows resources: {e}");
        }
        println!("cargo:warning=no Windows resource compiler ({e}): the manifest only, no icon");
        embed_manifest::embed_manifest(manifest()).expect("embedding the manifest");
    }
}
