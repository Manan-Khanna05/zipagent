//! The right-click menu entries, always pointed at the running executable,
//! so an app moved or updated in place re-registers itself correctly.

use std::path::PathBuf;

use anyhow::{Context, Result};

/// What the menu entries should run.
fn launcher() -> Result<PathBuf> {
    if let Some(appimage) = crate::platform::appimage() {
        return Ok(appimage);
    }
    std::env::current_exe().context("finding zipagent-gui itself")
}

/// Returns a line for each place an entry was written.
pub fn register() -> Result<Vec<String>> {
    let dirs = zipagent_shell::Dirs::current()?;
    zipagent_shell::register(&dirs, &launcher()?)
}

/// Returns a line for each menu that was skipped.
pub fn unregister() -> Result<Vec<String>> {
    zipagent_shell::unregister(&zipagent_shell::Dirs::current()?)
}

/// Returns the lines for menus that were skipped, such as a Thunar file
/// ZipAgent can't edit, so the switch can say so.
pub fn set_menu(on: bool) -> Result<Vec<String>> {
    if on {
        register().map(|places| {
            places
                .into_iter()
                .filter(|p| p.contains(": skipped, "))
                .collect()
        })
    } else {
        unregister()
    }
}
