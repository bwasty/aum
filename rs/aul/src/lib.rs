//! Shared AU/M core.
pub mod am;
pub mod shell;

pub const VERSION: &str = concat!("aum skill ", env!("CARGO_PKG_VERSION"));

/// The M1a shell binaries only expose version information.
pub fn skeleton(tool: &str, args: &[String]) -> i32 {
    match args {
        [arg] if arg == "--version" => {
            println!("{VERSION}");
            0
        }
        [arg] if arg.eq_ignore_ascii_case("version") => {
            println!("OK · version · {VERSION}");
            0
        }
        _ => {
            println!("FAIL · {tool} · not yet ported");
            2
        }
    }
}
pub mod agent;
pub mod am_cli;
pub mod board;
pub mod commands;
pub mod core;
pub mod line_edit;
pub mod stack;
pub mod workspace;

pub mod session;
mod session_backend;
mod session_trace;
