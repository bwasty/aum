mod harness;
mod serve;

use std::io::{self, IsTerminal};

fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let code = match args.as_slice() {
        [flag] if flag == "ui" => launch_ui(),
        [flag, rest @ ..] if flag == "serve" => serve::run(rest),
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
        process::{Command, Stdio},
    };

    ensure_host();
    let sibling = env::current_exe()
        .ok()
        .map(|exe| exe.with_file_name("aum-desk"));
    let binary = sibling
        .filter(|path| path.is_file())
        .unwrap_or_else(|| "aum-desk".into());
    match Command::new(binary).stdin(Stdio::null()).spawn() {
        Ok(_) => 0,
        Err(error) => {
            eprintln!("aum: could not start aum-desk ({error}); install it next to aum or on PATH");
            2
        }
    }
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
