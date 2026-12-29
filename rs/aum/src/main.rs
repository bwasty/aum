fn main() {
    std::process::exit(aul::core::run(
        &std::env::args().skip(1).collect::<Vec<_>>(),
    ));
}
