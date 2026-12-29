//! Native chat-shell and Unix adapters: commands never run through Python.
use crate::{core, shell};
use std::{
    env, fs,
    path::{Path, PathBuf},
    process::Command,
};

pub const NAMES: &[&str] = &[
    "LS", "RG", "TOP", "top", "TIME", "STATUS", "DAY", "HISTORY", "SPEC", "MORE", "HELP", "DIFF",
    "LOG", "TAG", "PS", "DF", "WC", "NEXT", "TASKS", "SHOW", "CAT", "ADD", "DROP", "UNDO", "EL",
    "summary", "SUMMARY", "def", "DEF", "HUD", "hud", "SKILL", "skill", "version", "VERSION", "C",
    ")))", "q", "s", "n", "t", "a", "d", "::", ".",
];
fn capture(program: &str, args: &[&str], cwd: &Path) -> Result<String, String> {
    let out = Command::new(program)
        .args(args)
        .current_dir(cwd)
        .output()
        .map_err(|e| e.to_string())?;
    if out.status.success() {
        Ok(String::from_utf8_lossy(&out.stdout).trim_end().into())
    } else {
        Err(String::from_utf8_lossy(&out.stderr).trim_end().into())
    }
}
fn report(w: &str, result: Result<String, String>) -> String {
    match result {
        Ok(out) => core::normal_page(&format!("OK · {w}"), &out),
        Err(e) => format!("FAIL · {w}\n{e}"),
    }
}
fn cwd() -> PathBuf {
    env::current_dir().unwrap_or_default()
}
fn inside(root: &Path, path: &str) -> Result<PathBuf, String> {
    let base = root.canonicalize().map_err(|e| e.to_string())?;
    let p = base.join(path).canonicalize().map_err(|e| e.to_string())?;
    if !p.starts_with(base) {
        return Err(format!("{path}: outside the current folder"));
    }
    Ok(p)
}
fn cat_path(root: &Path, arg: &str) -> Result<PathBuf, String> {
    if arg.starts_with('-') {
        return Err("options and stdin are not supported".into());
    }
    for path in [arg.to_string(), format!("{arg}.md")] {
        if let Ok(p) = inside(root, &path) {
            if p.is_file() {
                return Ok(p);
            }
        }
    }
    let raw = Path::new(arg);
    let parent = raw.parent().unwrap_or(Path::new("."));
    let name = raw.file_name().and_then(|n| n.to_str()).unwrap_or("");
    let parent = inside(root, &parent.to_string_lossy())?;
    let mut hits = Vec::new();
    if let Ok(entries) = fs::read_dir(parent) {
        for e in entries.flatten() {
            let n = e.file_name().to_string_lossy().to_string();
            if n.eq_ignore_ascii_case(name) || n.eq_ignore_ascii_case(&format!("{name}.md")) {
                let p = e.path().canonicalize().map_err(|e| e.to_string())?;
                if p.starts_with(root.canonicalize().map_err(|e| e.to_string())?) && p.is_file() {
                    hits.push(p)
                }
            }
        }
    }
    if hits.len() == 1 {
        Ok(hits.remove(0))
    } else if hits.is_empty() {
        Err(format!("{arg}: no such file"))
    } else {
        Err(format!("{arg}: ambiguous match"))
    }
}
fn history(arg: &str) -> String {
    let n = arg.parse().unwrap_or(10);
    let text = fs::read_to_string(shell::history()).unwrap_or_default();
    let lines: Vec<_> = text.lines().collect();
    if lines.is_empty() {
        return "PARTIAL · HISTORY\nempty".into();
    }
    core::normal_page(
        "OK · HISTORY",
        &lines[lines.len().saturating_sub(n)..].join("\n"),
    )
}
/// SHOW / CAT: a shipped spec (aum-data/*.md), or a file in the current folder (Python reference: chatsh.show).
const DATA_SPECS: &[(&str, &str)] = &[
    ("spec", "spec.md"),
    ("aum", "spec.md"),
    ("grammar", "grammar.md"),
    ("words", "words.md"),
    ("dictionary", "dictionary.md"),
    ("resolution", "resolution.md"),
    ("vocabularies", "vocabularies.md"),
    ("am", "am.md"),
];
const LEGACY_SPECS: &[&str] = &["git", "matrix", "cli", "transform", "obfuscation"];
fn cat_file(arg: &str) -> Option<String> {
    let here = cwd();
    let p = cat_path(&here, arg).ok()?;
    let text = fs::read_to_string(&p).ok()?;
    let base = here.canonicalize().ok()?;
    let rel = p
        .strip_prefix(&base)
        .unwrap_or(&p)
        .to_string_lossy()
        .to_string();
    let text = text.trim_end();
    Some(format!(
        "{rel} · {} lines\n{text}",
        text.lines().count().max(1)
    ))
}
fn show(arg: &str) -> String {
    if arg.is_empty() {
        let names: Vec<&str> = DATA_SPECS
            .iter()
            .map(|(k, _)| *k)
            .chain(LEGACY_SPECS.iter().copied())
            .collect();
        return format!("OK · SHOW\nSHOW <{}>", names.join("|"));
    }
    let ok = |t: &str| core::normal_page("OK · SHOW", t);
    let lower = arg.to_lowercase();
    let key = lower.rsplit_once('.').map(|(k, _)| k).unwrap_or(&lower);
    if arg.contains('/') || arg.contains('.') {
        if let Some(t) = cat_file(arg) {
            return ok(&t);
        }
    }
    if let Some((_, file)) = DATA_SPECS.iter().find(|(k, _)| *k == key) {
        let text = core::read(file);
        if !text.is_empty() {
            return ok(text.trim_end());
        }
    }
    if let Some(t) = cat_file(arg) {
        return ok(&t);
    }
    if let Some((_, file)) = DATA_SPECS.iter().find(|(k, _)| *k == key) {
        return format!("FAIL · SHOW\n{file} missing");
    }
    if LEGACY_SPECS.contains(&key) {
        return format!("FAIL · SHOW\nnotes/{key}.txt missing");
    }
    let near = DATA_SPECS
        .iter()
        .map(|(k, _)| *k)
        .chain(LEGACY_SPECS.iter().copied())
        .max_by(|a, b| shell::similarity(key, a).total_cmp(&shell::similarity(key, b)))
        .filter(|n| shell::similarity(key, n) >= 0.6);
    format!(
        "FAIL · SHOW\n{key}: no such spec{}",
        near.map(|n| format!(" · did you mean {n}?"))
            .unwrap_or_default()
    )
}
fn file_page(w: &str, arg: &str) -> String {
    let mut parts = arg.split_whitespace().peekable();
    let mut n = 10;
    let mut follow = false;
    let mut name = None;
    let mut start = 1;
    while let Some(p) = parts.next() {
        if p == "-n" {
            n = parts.next().and_then(|s| s.parse().ok()).unwrap_or(10)
        } else if p == "-f" && w == "tail" {
            follow = true
        } else if let Some(s) = p.strip_prefix('+') {
            start = s.parse::<usize>().unwrap_or(1).max(1)
        } else if name.is_none() {
            name = Some(p)
        } else {
            return format!("FAIL · {w} · usage: {w} [-n N] FILE");
        }
    }
    let Some(name) = name else {
        return format!("FAIL · {w} · needs FILE");
    };
    let text = match cat_path(&cwd(), name)
        .and_then(|p| fs::read_to_string(p).map_err(|e| e.to_string()))
    {
        Ok(t) => t,
        Err(e) => return format!("FAIL · {w} · {e}"),
    };
    let lines: Vec<_> = text.lines().collect();
    let total = lines.len();
    let (a, b) = if w == "head" {
        let a = start - 1;
        (a, a.saturating_add(n).min(total))
    } else {
        (total.saturating_sub(n), total)
    };
    if a >= total {
        return format!("PARTIAL · {w} {name} · no line {} ({total} lines)", a + 1);
    }
    let mut out = format!(
        "OK · {w} {}{name} · lines {}–{b} of {total}\n{}",
        if follow { "-f " } else { "" },
        a + 1,
        lines[a..b].join("\n")
    );
    if w == "head" && b < total {
        out += &format!("\n⏎ head -n {n} {name} +{}", b + 1)
    }
    out
}
pub fn dispatch(w: &str, arg: &str) -> Option<String> {
    let root = core::root();
    Some(match w {
        "LS" | "ls" => {
            let path = if arg.is_empty() { "." } else { arg };
            let here = cwd();
            match inside(&here, path) {
                Ok(p) => report("LS", capture("ls", &["-p", &p.to_string_lossy()], &here)),
                Err(e) => format!("FAIL · LS\n{e}"),
            }
        }
        "RG" | "rg" | "GREP" => {
            if arg.is_empty() {
                "FAIL · RG\nRG needs a pattern".into()
            } else {
                let result = capture(
                    "rg",
                    &[
                        "-n",
                        "-i",
                        "--max-columns",
                        "120",
                        "--max-columns-preview",
                        "-g",
                        "!repos",
                        "-g",
                        "!transcripts",
                        "--",
                        arg,
                        ".",
                    ],
                    &cwd(),
                );
                match result {
                    Err(e) if e.is_empty() => "PARTIAL · RG\nno hits".into(),
                    Ok(text) => core::normal_page(
                        "OK · RG",
                        &text.lines().take(30).collect::<Vec<_>>().join("\n"),
                    ),
                    Err(e) => format!("FAIL · RG\n{e}"),
                }
            }
        }
        "SHOW" | "CAT" | "show" => show(arg),
        "TIME" | "TIME?" | "time" | "DATE" => {
            report("TIME", capture("date", &["+%a %d %b %H:%M"], &cwd()))
        }
        "HISTORY" | "history" | "HIST" => history(arg),
        "SPEC" | "spec" => {
            let text = core::read("spec.md");
            let lines: Vec<_> = text
                .lines()
                .filter(|l| {
                    if arg.is_empty() {
                        l.starts_with('#')
                    } else {
                        l.to_lowercase().contains(&arg.to_lowercase())
                    }
                })
                .collect();
            if lines.is_empty() {
                "PARTIAL · SPEC\nno hits".into()
            } else {
                core::normal_page("OK · SPEC", &lines.join("\n"))
            }
        }
        "TAG" | "tag" => report(
            "TAG",
            capture(
                "git",
                &[
                    "tag",
                    "-l",
                    "spec-*",
                    "archetype/*",
                    "--sort=version:refname",
                    "--format=%(refname:short)  %(taggerdate:format:%H:%M)  %(objectname:short)",
                ],
                &cwd(),
            ),
        ),
        "DIFF" | "diff" => {
            let mut args = vec!["diff", "--no-ext-diff"];
            let refname = if arg.starts_with(|c: char| c.is_ascii_digit()) {
                format!("spec-{arg}")
            } else {
                arg.into()
            };
            if !refname.is_empty() {
                if refname.starts_with('-') {
                    return Some("FAIL · DIFF · invalid ref".into());
                }
                args.push(&refname)
            }
            let r = capture("git", &args, &cwd());
            match r {
                Ok(s) if s.is_empty() => "OK · DIFF\nno spec changes".into(),
                Ok(s) => format!("OK · DIFF\n{s}"),
                Err(e) => format!("FAIL · DIFF\n{e}"),
            }
        }
        "PS" | "ps" => {
            let text = capture("ps", &["-eo", "etime,args"], &cwd());
            report(
                "PS",
                text.map(|x| {
                    x.lines()
                        .filter(|l| l.contains("claude --mcp"))
                        .collect::<Vec<_>>()
                        .join("\n")
                }),
            )
        }
        "DF" | "df" => report("DF", capture("df", &["-h", "."], &cwd())),
        "WC" | "wc" => {
            if arg.is_empty() {
                let rows = ["spec.md", "grammar.md", "words.md", "dictionary.md"]
                    .iter()
                    .map(|name| {
                        let s = core::read(name);
                        format!(
                            "{} {} {name}",
                            s.lines().count(),
                            s.split_whitespace().count()
                        )
                    })
                    .collect::<Vec<_>>()
                    .join("\n");
                core::normal_page("OK · WC", &rows)
            } else {
                match cat_path(&cwd(), arg)
                    .and_then(|p| fs::read_to_string(p).map_err(|e| e.to_string()))
                {
                    Ok(s) => format!(
                        "OK · WC\n{} {} {arg}",
                        s.lines().count(),
                        s.split_whitespace().count()
                    ),
                    Err(e) => format!("FAIL · WC\n{e}"),
                }
            }
        }
        "top" => report("top", capture("uptime", &[], &cwd())),
        "LOG" | "log" => {
            let date = capture("date", &["+%Y-%m-%d"], &cwd()).unwrap_or_default();
            let p = root.join("memory").join(format!("{date}.md"));
            let text = fs::read_to_string(p).unwrap_or_default();
            let n = arg.parse::<usize>().unwrap_or(8);
            let lines = text
                .lines()
                .filter(|l| l.starts_with("- "))
                .rev()
                .take(n)
                .collect::<Vec<_>>();
            if lines.is_empty() {
                "PARTIAL · LOG\nno notes today".into()
            } else {
                core::normal_page("OK · LOG", &lines.join("\n"))
            }
        }
        "DAY" | "day" => {
            let p = root.join("scripts/day-start.sh");
            if !p.is_file() {
                "FAIL · DAY\nscripts/day-start.sh not found".into()
            } else {
                "FAIL · DAY · external script requires explicit shell execution".into()
            }
        }
        "cat" => {
            if arg.is_empty() {
                "FAIL · cat · needs a FILE (read-only: cat FILE…)".into()
            } else {
                let mut body = String::new();
                for name in arg.split_whitespace() {
                    match cat_path(&cwd(), name)
                        .and_then(|p| fs::read_to_string(p).map_err(|e| e.to_string()))
                    {
                        Ok(s) => body += &s,
                        Err(e) => return Some(format!("FAIL · cat {arg} · {e}")),
                    }
                }
                format!(
                    "OK · cat {arg} · {} lines\n{}",
                    body.lines().count(),
                    body.trim_end()
                )
            }
        }
        "head" | "tail" => file_page(w, arg),
        "pwd" => format!("OK · pwd · {}", cwd().display()),
        "cd" => {
            let p = if arg.is_empty() {
                root.clone()
            } else if let Some(t) = arg.strip_prefix("~/") {
                shell::home().join(t)
            } else {
                PathBuf::from(arg)
            };
            match inside(&root, &p.to_string_lossy())
                .and_then(|p| env::set_current_dir(p).map_err(|e| e.to_string()))
            {
                Ok(()) => format!("OK · cd · {}", cwd().display()),
                Err(e) => format!("FAIL · cd · {e}"),
            }
        }
        "git" => {
            if matches!(arg, "st" | "status") {
                let r = capture("git", &["status", "--short", "--branch"], &cwd());
                match r {
                    Ok(s) => {
                        let mut l = s.lines();
                        let branch = l.next().unwrap_or("## ?").trim_start_matches("## ");
                        let rest = l.collect::<Vec<_>>();
                        if rest.is_empty() {
                            format!("OK · git st · {branch} · clean")
                        } else {
                            format!(
                                "OK · git st · {branch} · {} changed\n{}\n⏎ git diff",
                                rest.len(),
                                rest.join("\n")
                            )
                        }
                    }
                    Err(e) => format!("FAIL · git st · {e}"),
                }
            } else if arg == "diff" {
                report(
                    "git diff",
                    capture("git", &["diff", "--no-ext-diff"], &cwd()),
                )
            } else {
                format!(
                    "FAIL · git {arg} · prototype knows: git st, git diff (anything else: bash)"
                )
            }
        }
        "find" if !arg.is_empty() => report(
            "find",
            capture(
                "find",
                &[".", "-name", ".git", "-prune", "-o", "-name", arg, "-print"],
                &cwd(),
            ),
        ),
        "du" => {
            let p = if arg.is_empty() { "." } else { arg };
            report("du", capture("du", &["-sh", p], &cwd()))
        }
        // No arbitrary evaluator or implicit destructive shell routing.
        "rm" | "kill" | "mv" | "cp" | "confirm" | "make" | "EL" => {
            format!("FAIL · {w} · use aumsh and its explicit confirmation gate")
        }
        _ => return None,
    })
}
