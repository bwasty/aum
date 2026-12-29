use crate::am::{expand, is_am_line, unescape_literal, PRIMITIVES};

const HELP: &str = r#"am: AUM Minimal — K-inspired dense core for AUM.

Each primitive is a single ASCII character that expands mechanically to an existing AU/M word.
Entry: a line starting with ';' is in dense mode. ';;' at line start = literal ';' (not dense).

Usage:
  am expand LINE   show the AU/M expansion (no execution)
  am prims         print the primitive table
  am validate      check that all expansion targets exist in their sources
  ;LINE            (via aum shell) run LINE in dense mode"#;

const CHEAT: &str = r#"am cheat sheet
─────────────
Approval   .   approve           Flow    > MORE   * TOP   n NEXT
Stack      - drop   + add        Query   ? def/HELP   ! SHOW
Shell      l LS   g RG   s STATUS        AUM     # summary   @ HUD
Git        d DIFF                        Exit    q quit
Tasks      t TOP (tasks)         Load    p PS   f DF   (top: load)

Adverb: >/ or n/ = fold (repeat until fixed point, max 20)
        \ = backtrack (reserved, TASKS #16)
Comment: // to end of line     Escape: ;; at start = literal ;
REPL: am (no args) = dense mode, \cmd = plain AUM, q = quit
"#;

fn prims() {
    println!(
        "OK · am prims\n| Prim | Monadic | Dyadic | Source |\n|------|---------|--------|--------|"
    );
    let mut prims = PRIMITIVES.to_vec();
    prims.sort_by_key(|p| (p.source, p.key));
    for p in prims {
        let dyadic = p
            .dyadic
            .map(|d| format!("{d} X"))
            .unwrap_or_else(|| "—".into());
        println!(
            "| `{}` | `{}` | `{}` | {} |",
            p.key,
            p.monadic.unwrap_or("—"),
            dyadic,
            p.source
        );
    }
    println!(
        r#"
**Adverbs** (postfix after primitive):
| Adverb | Name | Meaning |
|--------|------|---------|
| `/` | fold | repeat until fixed point (max 20) |
| `\` | backtrack | **reserved** (TASKS #16) |"#
    );
}

fn self_test() -> i32 {
    let examples = [
        (";s", "STATUS"),
        (";?foo", "def foo"),
        (";g pat", "RG pat"),
        (";g \"foo bar\"", "RG foo bar"),
        (";!spec", "SHOW spec"),
        (";.", "."),
        (";-", "d"),
        (";>", "MORE"),
        (";#", "summary"),
        (";l", "LS"),
        (";l aum", "LS aum"),
        (";q", "q"),
        (";t", "TOP"),
        (";p", "PS"),
        (";f", "DF"),
        (";n", "NEXT"),
        (";*", "TOP"),
        (";+item", "a:item"),
        (";@", "HUD"),
        (";*n", "TOP NEXT"),
        (";s>", "STATUS MORE"),
        (";sn", "STATUS NEXT"),
        (";l>", "LS MORE"),
        (";*>", "TOP MORE"),
        (";.-", ". d"),
        (";>/", "MORE /fold (until fixed point, max 20)"),
        (";n/", "NEXT /fold (until fixed point, max 20)"),
        (
            ";s> // status then more",
            "STATUS MORE  // status then more",
        ),
        (";# // just a summary", "summary  // just a summary"),
    ];
    let mut messages: Vec<(bool, String)> = examples
        .iter()
        .map(|(line, expected)| {
            let result = expand(line);
            let ok = result.as_deref() == Ok(*expected);
            (
                ok,
                if ok {
                    format!("{line} → {expected}")
                } else {
                    format!("{line} → expected '{expected}', got {result:?}")
                },
            )
        })
        .collect();
    messages.extend([
        (
            !is_am_line(";;foo"),
            ";;foo is NOT an am-line (literal escape)".into(),
        ),
        (is_am_line(";foo"), ";foo IS an am-line".into()),
        (
            unescape_literal(";;foo") == ";foo",
            ";;foo unescapes to ;foo".into(),
        ),
        (
            expand(";n\\").is_err_and(|e| e.contains("backtrack") && e.contains("TASKS #16")),
            ";n\\ FAILs (backtrack reserved)".into(),
        ),
        (
            expand(";?foo/").is_err_and(|e| e.contains("not iterable")),
            ";?foo/ FAILs (? not iterable)".into(),
        ),
    ]);
    let passed = messages.iter().filter(|(ok, _)| *ok).count();
    let all = passed == messages.len();
    println!(
        "{} · am test · {passed}/{} passed",
        if all { "OK" } else { "FAIL" },
        messages.len()
    );
    for (ok, message) in messages {
        println!("{} {message}", if ok { "OK  " } else { "FAIL" });
    }
    if all {
        0
    } else {
        2
    }
}

fn validate() -> i32 {
    let mut targets = PRIMITIVES.to_vec();
    targets.sort_by_key(|p| p.key);
    let grammar = include_str!("../../../aum/aum-data/grammar.md");
    let mut findings = Vec::new();
    for p in targets {
        let mut words = Vec::new();
        for word in [p.monadic, p.dyadic].into_iter().flatten() {
            let w = if word == "a:" { "ADD" } else { word };
            if !words.contains(&w) {
                words.push(w)
            }
        }
        for word in words {
            let exists = if p.source == "grammar" {
                grammar.contains(word)
            } else {
                crate::commands::NAMES.contains(&word)
            };
            findings.push((
                exists,
                format!(
                    "{} '{}' → {word} ({} in {})",
                    if exists { "OK  " } else { "FAIL" },
                    p.key,
                    if exists { "found" } else { "NOT found" },
                    p.source
                ),
            ));
        }
    }
    let ok = findings.iter().all(|(ok, _)| *ok);
    println!("{} · am validate", if ok { "OK" } else { "FAIL" });
    for (_, line) in findings {
        println!("{line}")
    }
    if ok {
        0
    } else {
        2
    }
}

pub fn run(args: &[String]) -> i32 {
    let Some(cmd) = args.first() else {
        return crate::core::repl(true);
    };
    match cmd.to_lowercase().as_str() {
        "--version" => println!("{}", crate::VERSION),
        "version" => println!("OK · version · {}", crate::VERSION),
        "expand" => {
            let rest = args[1..].join(" ");
            if rest.is_empty() {
                println!("FAIL · am expand · needs a dense line: am expand ;s");
                return 2;
            }
            let line = if rest.starts_with(';') {
                rest
            } else {
                format!(";{rest}")
            };
            match expand(&line) {
                Ok(result) => println!("OK · am expand\n{line}\n→ {result}"),
                Err(error) => {
                    println!("FAIL · am expand · {error}");
                    return 2;
                }
            }
        }
        "prims" => prims(),
        "cheat" => println!("OK · am cheat\n{CHEAT}"),
        "help" => println!("OK · am help\n{HELP}"),
        "test" => return self_test(),
        "validate" => {
            return validate();
        }
        unknown => {
            println!("FAIL · am {unknown} · unknown subcommand (expand | prims | cheat | validate | test | help)");
            return 2;
        }
    }
    0
}
