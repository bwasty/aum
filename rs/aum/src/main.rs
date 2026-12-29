mod backend;
mod harness;

use std::io::{self, IsTerminal};

fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let code = match args.as_slice() {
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
