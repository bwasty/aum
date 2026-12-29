fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let code = match args.first().map(String::as_str) {
        None => aul::shell::repl(),
        Some("--version" | "version") => aul::skeleton("aumsh", &args),
        Some("-n") if args.len() == 1 => {
            println!("usage: aumsh -n LINE");
            2
        }
        Some("-n") => match aul::shell::translate(&args[1..].join(" ")) {
            Ok(t) => {
                println!("{}", t.show());
                0
            }
            Err(e) => {
                println!("{e}");
                1
            }
        },
        _ => {
            print!("{}", include_str!("../../aul/src/aumsh-help.txt"));
            2
        }
    };
    std::process::exit(code);
}
