mod harness;
mod serve;

use std::io::{self, IsTerminal};

fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let code = match args.as_slice() {
        [flag] if flag == "ui" || flag == "desktop" => launch_ui(),
        [flag, rest @ ..] if flag == "serve" => serve::run(rest),
        [flag, rest @ ..] if flag == "upgrade" => upgrade(rest),
        [flag] if flag == "--repl" => aul::core::repl(false),
        [] if io::stdin().is_terminal() && io::stdout().is_terminal() => launch(None),
        [flag, name] if flag == "--agent" => launch(Some(name)),
        _ => aul::core::run(&args),
    };
    std::process::exit(code);
}

fn launch(agent: Option<&str>) -> i32 {
    match harness::run(agent) {
        Ok(()) => 0,
        Err(error) => {
            eprintln!("aum: {error}");
            2
        }
    }
}

#[cfg(target_os = "macos")]
fn launch_ui() -> i32 {
    use std::{
        env,
        io::ErrorKind,
        path::PathBuf,
        process::{Command, Stdio},
    };

    ensure_host();
    let current_exe = env::current_exe().ok();
    // Keep the old binary name available for one release.
    for name in ["aum-desktop", "aum-desk"] {
        let sibling = current_exe.as_ref().map(|exe| exe.with_file_name(name));
        for binary in sibling.into_iter().chain([PathBuf::from(name)]) {
            match Command::new(&binary).stdin(Stdio::null()).spawn() {
                Ok(_) => return 0,
                Err(error) if error.kind() == ErrorKind::NotFound => continue,
                Err(error) => {
                    eprintln!("aum: could not start {} ({error})", binary.display());
                    return 2;
                }
            }
        }
    }
    eprintln!("aum: install aum-desktop next to aum or on PATH");
    2
}

/// The window also hosts the phone app: start `aum serve` in the background unless one already answers.
#[cfg(target_os = "macos")]
fn ensure_host() {
    use std::{net::TcpStream, process::Stdio, time::Duration};
    let addr = ("127.0.0.1", serve::DEFAULT_PORT);
    let up = std::net::ToSocketAddrs::to_socket_addrs(&addr)
        .ok()
        .and_then(|mut a| a.next())
        .is_some_and(|a| TcpStream::connect_timeout(&a, Duration::from_millis(200)).is_ok());
    if up {
        return;
    }
    if let Ok(exe) = std::env::current_exe() {
        let _ = std::process::Command::new(exe)
            .arg("serve")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn();
    }
}

#[cfg(not(target_os = "macos"))]
fn launch_ui() -> i32 {
    eprintln!("aum: not built with ui");
    2
}

/// `aum upgrade [--tag vX.Y.Z | --path CHECKOUT]`: reinstall aum, aumsh and am with cargo (latest main by default).
/// Prints the cargo line first, then runs it in this terminal. A Homebrew install upgrades with brew instead.
fn upgrade(args: &[String]) -> i32 {
    use std::process::Command;
    const REPO: &str = "https://github.com/bwasty/aum.git";
    if let Ok(exe) = std::env::current_exe() {
        let path = exe.to_string_lossy().to_string();
        if path.contains("/Cellar/") || path.contains("/homebrew/") || path.contains("/linuxbrew/") {
            println!("OK · upgrade · installed by Homebrew: run brew upgrade aum");
            return 0;
        }
    }
    let mut runs: Vec<Vec<String>> = Vec::new();
    let base = ["install", "--locked", "--force"].map(String::from);
    match args {
        [] => runs.push([&base[..], &["--git".into(), REPO.into(), "aum".into(), "aumsh".into(), "aum-am".into()]].concat()),
        [flag, tag] if flag == "--tag" => runs.push(
            [&base[..], &["--git".into(), REPO.into(), "--tag".into(), tag.clone(), "aum".into(), "aumsh".into(), "aum-am".into()]].concat(),
        ),
        [flag, dir] if flag == "--path" => {
            for crate_dir in ["aum", "aumsh", "am"] {
                runs.push([&base[..], &["--path".into(), format!("{dir}/rs/{crate_dir}")]].concat());
            }
        }
        _ => {
            eprintln!("usage: aum upgrade [--tag vX.Y.Z | --path CHECKOUT]");
            return 2;
        }
    }
    for run in runs {
        println!("$ cargo {}", run.join(" "));
        match Command::new("cargo").args(&run).status() {
            Ok(status) if status.success() => {}
            Ok(status) => {
                eprintln!("FAIL · upgrade · cargo exited {}", status.code().unwrap_or(1));
                return status.code().unwrap_or(1);
            }
            Err(error) => {
                eprintln!("FAIL · upgrade · cargo not found ({error}); install Rust from rustup.rs");
                return 2;
            }
        }
    }
    println!("OK · upgrade · aum, aumsh and am reinstalled");
    0
}
