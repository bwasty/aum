fn main() {
    std::process::exit(aul::am_cli::run(
        &std::env::args().skip(1).collect::<Vec<_>>(),
    ));
}
