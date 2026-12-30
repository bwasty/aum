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

/// `aum upgrade [--main | --tag vX.Y.Z | --path CHECKOUT]`: reinstall aum, aumsh and am with cargo.
/// Default follows how aum was installed (cargo's record in $CARGO_HOME/.crates2.json): crates.io → the
/// latest release; `--git` → the latest commit of the same branch (main if none); `--path` → that checkout
/// again. Unknown → crates.io. Prints the cargo line first, then runs it. Homebrew: brew upgrade instead.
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
    let crates = || -> Vec<String> { ["aum", "aumsh", "aum-am"].map(String::from).to_vec() };
    let git = |extra: &[String]| -> Vec<String> { [&base[..], &["--git".into(), REPO.into()], extra, &crates()].concat() };
    let source = match args {
        [] => install_source(),
        [flag] if flag == "--main" => Source::Git(None),
        [flag, tag] if flag == "--tag" => Source::Tag(tag.clone()),
        [flag, dir] if flag == "--path" => Source::Path(format!("{dir}/rs")),
        _ => {
            eprintln!("usage: aum upgrade [--main | --tag vX.Y.Z | --path CHECKOUT]");
            return 2;
        }
    };
    match &source {
        Source::Crates => runs.push([&base[..], &crates()].concat()),
        Source::Git(None) => runs.push(git(&[])),
        Source::Git(Some(branch)) => runs.push(git(&["--branch".into(), branch.clone()])),
        Source::Tag(tag) => runs.push(git(&["--tag".into(), tag.clone()])),
        Source::Path(rs) => {
            for crate_dir in ["aum", "aumsh", "am"] {
                runs.push([&base[..], &["--path".into(), format!("{rs}/{crate_dir}")]].concat());
            }
        }
    }
    if args.is_empty() {
        println!("aum upgrade · installed from {}", source.describe());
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

enum Source {
    Crates,
    Git(Option<String>),
    Tag(String),
    Path(String),
}

impl Source {
    fn describe(&self) -> String {
        match self {
            Self::Crates => "crates.io: the latest release".into(),
            Self::Git(None) => "git: the latest main".into(),
            Self::Git(Some(b)) => format!("git branch {b}: its latest commit"),
            Self::Tag(t) => format!("git tag {t}"),
            Self::Path(p) => format!("the checkout {p}"),
        }
    }
}

/// How cargo installed the running `aum`: reads $CARGO_HOME/.crates2.json (key "aum 1.5.1 (<source>)").
fn install_source() -> Source {
    let home = std::env::var("CARGO_HOME").ok().filter(|v| !v.is_empty())
        .or_else(|| std::env::var("HOME").ok().map(|h| format!("{h}/.cargo")));
    let Some(text) = home.and_then(|h| std::fs::read_to_string(format!("{h}/.crates2.json")).ok()) else {
        return Source::Crates;
    };
    let Ok(json) = serde_json::from_str::<serde_json::Value>(&text) else { return Source::Crates };
    let Some(installs) = json["installs"].as_object() else { return Source::Crates };
    let Some(key) = installs.keys().find(|k| k.starts_with("aum ")) else { return Source::Crates };
    parse_source(key)
}

fn parse_source(key: &str) -> Source {
    let src = key.split_once(" (").map_or("", |(_, s)| s.trim_end_matches(')'));
    if let Some(rest) = src.strip_prefix("git+") {
        let url = rest.split('#').next().unwrap_or(rest);
        let query = url.split_once('?').map_or("", |(_, q)| q);
        for pair in query.split('&') {
            if let Some(b) = pair.strip_prefix("branch=") {
                return Source::Git(Some(b.to_string()));
            }
            if pair.starts_with("tag=") || pair.starts_with("rev=") {
                return Source::Crates;
            }
        }
        return Source::Git(None);
    }
    if let Some(path) = src.strip_prefix("path+file://") {
        // .../rs/aum → .../rs
        return Source::Path(path.trim_end_matches('/').trim_end_matches("/aum").to_string());
    }
    Source::Crates
}

#[cfg(test)]
mod upgrade_tests {
    use super::{parse_source, Source};

    fn kind(key: &str) -> String {
        match parse_source(key) {
            Source::Crates => "crates".into(),
            Source::Git(None) => "main".into(),
            Source::Git(Some(b)) => format!("branch:{b}"),
            Source::Tag(t) => format!("tag:{t}"),
            Source::Path(p) => format!("path:{p}"),
        }
    }

    #[test]
    fn sources() {
        assert_eq!(kind("aum 1.5.1 (registry+https://github.com/rust-lang/crates.io-index)"), "crates");
        assert_eq!(kind("aum 1.5.1 (git+https://github.com/bwasty/aum.git#33db712)"), "main");
        assert_eq!(kind("aum 1.5.1 (git+https://github.com/bwasty/aum.git?branch=dev#abc)"), "branch:dev");
        assert_eq!(kind("aum 1.5.0 (git+https://github.com/bwasty/aum.git?tag=v1.5.0#abc)"), "crates");
        assert_eq!(kind("aum 1.5.0 (path+file:///Users/b/code/bwasty/aum/rs/aum)"), "path:/Users/b/code/bwasty/aum/rs");
        assert_eq!(kind("aum 1.5.0 (sparse+https://index.crates.io/)"), "crates");
    }
}
