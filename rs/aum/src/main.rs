mod harness;

use std::io::{self, IsTerminal};

fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let code = match args.as_slice() {
        [flag] if flag == "ui" => launch_ui(),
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

#[cfg(not(target_os = "macos"))]
fn launch_ui() -> i32 {
    eprintln!("aum: not built with ui");
    2
}
