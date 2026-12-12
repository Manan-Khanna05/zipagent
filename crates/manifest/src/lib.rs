//! Content-integrity manifests.
//!
//! Records a SHA-256 and size for every file in a folder, then re-verifies the
//! folder against that record later. Extracting in place removes the archive,
//! so a manifest written right after extraction is the only way to re-check the
//! output against a known-good baseline once the archive is gone. The manifest
//! is plain JSON, so other tools can read it too.
//!
//! Shared by the `zipagent` CLI (`manifest` / `verify-manifest`) and the
//! desktop app, so both produce and read the exact same format.

use std::fs::{self, File};
use std::io::Read;
use std::path::{Path, PathBuf};

use anyhow::{Context, Result, bail};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

/// Default manifest file name, written into the folder it describes.
pub const DEFAULT_NAME: &str = "zipagent-manifest.json";

/// On-disk format version, so a future change can be detected.
const FORMAT_VERSION: u32 = 1;
const ALGORITHM: &str = "sha256";

/// A manifest of a folder's file contents.
#[derive(Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Manifest {
    pub format: u32,
    pub tool: String,
    pub algorithm: String,
    /// Entries sorted by path, so the manifest is deterministic.
    pub files: Vec<Entry>,
}

/// One file's record: its folder-relative path (always `/`-separated), hash and size.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
pub struct Entry {
    pub path: String,
    pub sha256: String,
    pub size: u64,
}

/// The result of verifying a folder against a manifest.
#[derive(Debug, Default, Serialize, PartialEq, Eq)]
pub struct Report {
    /// Number of files whose hash and size matched.
    pub ok: usize,
    /// Paths whose contents differ from the manifest.
    pub changed: Vec<String>,
    /// Paths in the manifest that are missing from the folder.
    pub missing: Vec<String>,
    /// Paths in the folder not listed in the manifest (only with `strict`).
    pub extra: Vec<String>,
}

impl Report {
    /// Whether the folder matches the manifest exactly.
    pub fn is_clean(&self) -> bool {
        self.changed.is_empty() && self.missing.is_empty() && self.extra.is_empty()
    }
}

/// Hashes a file with SHA-256, returning the lowercase hex digest and its size.
fn hash_file(path: &Path) -> Result<(String, u64)> {
    let mut file =
        File::open(path).with_context(|| format!("opening {} to hash it", path.display()))?;
    let mut hasher = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    let mut size: u64 = 0;
    loop {
        let n = file
            .read(&mut buf)
            .with_context(|| format!("reading {} to hash it", path.display()))?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
        size += n as u64;
    }
    let digest = hasher.finalize();
    let mut hex = String::with_capacity(64);
    for byte in digest {
        hex.push_str(&format!("{byte:02x}"));
    }
    Ok((hex, size))
}

/// The folder-relative path of `path` under `root`, with `/` separators.
fn relative(root: &Path, path: &Path) -> Result<String> {
    let rel = path
        .strip_prefix(root)
        .with_context(|| format!("{} is not inside {}", path.display(), root.display()))?;
    let mut out = String::new();
    for (i, part) in rel.components().enumerate() {
        if i > 0 {
            out.push('/');
        }
        out.push_str(&part.as_os_str().to_string_lossy());
    }
    Ok(out)
}

/// Collects every regular file under `root`, skipping the paths in `skip` and
/// not following symbolic links. Returns absolute paths.
fn collect_files(root: &Path, skip: &[PathBuf]) -> Result<Vec<PathBuf>> {
    let mut files = Vec::new();
    let mut stack = vec![root.to_path_buf()];
    while let Some(dir) = stack.pop() {
        let entries =
            fs::read_dir(&dir).with_context(|| format!("reading the folder {}", dir.display()))?;
        for entry in entries {
            let entry = entry.with_context(|| format!("reading an entry of {}", dir.display()))?;
            let path = entry.path();
            if skip.iter().any(|s| s == &path) {
                continue;
            }
            // symlink_metadata does not follow links, so a link is never
            // descended into and never hashed through its target.
            let meta = fs::symlink_metadata(&path)
                .with_context(|| format!("reading {}", path.display()))?;
            let file_type = meta.file_type();
            if file_type.is_dir() {
                stack.push(path);
            } else if file_type.is_file() {
                files.push(path);
            }
            // Symlinks, devices, fifos and sockets are not part of the content.
        }
    }
    Ok(files)
}

/// Builds a manifest of `root`'s files, skipping the absolute paths in `skip`
/// (typically the manifest file itself).
pub fn build(root: &Path, skip: &[PathBuf]) -> Result<Manifest> {
    let mut files = Vec::new();
    for path in collect_files(root, skip)? {
        let rel = relative(root, &path)?;
        let (sha256, size) = hash_file(&path)?;
        files.push(Entry {
            path: rel,
            sha256,
            size,
        });
    }
    files.sort();
    Ok(Manifest {
        format: FORMAT_VERSION,
        tool: concat!("zipagent ", env!("CARGO_PKG_VERSION")).to_string(),
        algorithm: ALGORITHM.to_string(),
        files,
    })
}

/// Serializes a manifest to pretty JSON.
pub fn to_json(manifest: &Manifest) -> Result<String> {
    Ok(serde_json::to_string_pretty(manifest)?)
}

/// Writes a manifest to `out`, via a temporary file so a crash never leaves a
/// half-written manifest under the final name.
pub fn write(manifest: &Manifest, out: &Path) -> Result<()> {
    let json = to_json(manifest)?;
    let tmp = out.with_extension("json.zipagent-part");
    fs::write(&tmp, json.as_bytes()).with_context(|| format!("writing {}", tmp.display()))?;
    fs::rename(&tmp, out)
        .with_context(|| format!("renaming {} to {}", tmp.display(), out.display()))?;
    Ok(())
}

/// Reads and validates a manifest from disk.
pub fn read(path: &Path) -> Result<Manifest> {
    let text = fs::read_to_string(path)
        .with_context(|| format!("reading the manifest {}", path.display()))?;
    let manifest: Manifest = serde_json::from_str(&text)
        .with_context(|| format!("parsing the manifest {}", path.display()))?;
    if manifest.algorithm != ALGORITHM {
        bail!(
            "the manifest {} uses algorithm {:?}, but this build only verifies {:?}",
            path.display(),
            manifest.algorithm,
            ALGORITHM
        );
    }
    Ok(manifest)
}

/// Verifies `root` against `manifest`. With `strict`, also reports files in the
/// folder that the manifest does not list, skipping the paths in `skip` (the
/// manifest file itself).
pub fn verify(root: &Path, manifest: &Manifest, strict: bool, skip: &[PathBuf]) -> Result<Report> {
    let mut report = Report::default();
    for entry in &manifest.files {
        let path = root.join(&entry.path);
        if !path.is_file() {
            report.missing.push(entry.path.clone());
            continue;
        }
        let (sha256, size) = hash_file(&path)?;
        if size == entry.size && sha256 == entry.sha256 {
            report.ok += 1;
        } else {
            report.changed.push(entry.path.clone());
        }
    }
    if strict {
        let listed: std::collections::HashSet<&str> =
            manifest.files.iter().map(|e| e.path.as_str()).collect();
        for path in collect_files(root, skip)? {
            let rel = relative(root, &path)?;
            if !listed.contains(rel.as_str()) {
                report.extra.push(rel);
            }
        }
        report.extra.sort();
    }
    report.changed.sort();
    report.missing.sort();
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn write_file(root: &Path, rel: &str, contents: &[u8]) {
        let path = root.join(rel);
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent).unwrap();
        }
        fs::write(path, contents).unwrap();
    }

    #[test]
    fn builds_and_verifies_a_clean_folder() {
        let dir = tempfile::tempdir().unwrap();
        let root = dir.path();
        write_file(root, "a.txt", b"hello");
        write_file(root, "sub/b.bin", b"world!!");

        let manifest = build(root, &[]).unwrap();
        assert_eq!(manifest.files.len(), 2);
        // Deterministic, sorted, forward-slash paths.
        assert_eq!(manifest.files[0].path, "a.txt");
        assert_eq!(manifest.files[1].path, "sub/b.bin");
        assert_eq!(manifest.files[0].size, 5);
        // Known SHA-256 of "hello".
        assert_eq!(
            manifest.files[0].sha256,
            "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
        );

        let report = verify(root, &manifest, true, &[]).unwrap();
        assert!(report.is_clean(), "{report:?}");
        assert_eq!(report.ok, 2);
    }

    #[test]
    fn detects_changed_missing_and_extra() {
        let dir = tempfile::tempdir().unwrap();
        let root = dir.path();
        write_file(root, "keep.txt", b"same");
        write_file(root, "edit.txt", b"before");
        write_file(root, "gone.txt", b"temporary");

        let manifest = build(root, &[]).unwrap();

        // Change one file, remove another, add a new one.
        fs::write(root.join("edit.txt"), b"after-edit").unwrap();
        fs::remove_file(root.join("gone.txt")).unwrap();
        write_file(root, "new.txt", b"surprise");

        let report = verify(root, &manifest, true, &[]).unwrap();
        assert!(!report.is_clean());
        assert_eq!(report.changed, vec!["edit.txt".to_string()]);
        assert_eq!(report.missing, vec!["gone.txt".to_string()]);
        assert_eq!(report.extra, vec!["new.txt".to_string()]);
        assert_eq!(report.ok, 1);

        // Without strict, an extra file is not reported.
        let lenient = verify(root, &manifest, false, &[]).unwrap();
        assert!(lenient.extra.is_empty());
    }

    #[test]
    fn round_trips_through_json_and_skips_requested_paths() {
        let dir = tempfile::tempdir().unwrap();
        let root = dir.path();
        write_file(root, "data.txt", b"payload");
        let out = root.join(DEFAULT_NAME);

        let manifest = build(root, std::slice::from_ref(&out)).unwrap();
        write(&manifest, &out).unwrap();
        assert!(out.is_file());

        let loaded = read(&out).unwrap();
        assert_eq!(loaded, manifest);
        // The manifest file itself is not recorded.
        assert!(loaded.files.iter().all(|e| e.path != DEFAULT_NAME));

        // Verifying skips the manifest file too, so strict stays clean.
        let report = verify(root, &loaded, true, &[out]).unwrap();
        assert!(report.is_clean(), "{report:?}");
    }

    #[test]
    fn rejects_a_manifest_with_an_unknown_algorithm() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("m.json");
        fs::write(
            &path,
            br#"{"format":1,"tool":"x","algorithm":"md5","files":[]}"#,
        )
        .unwrap();
        assert!(read(&path).is_err());
    }
}
