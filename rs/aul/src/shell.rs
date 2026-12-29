use std::{
    collections::BTreeMap,
    env, fs,
    io::{self, IsTerminal, Write},
    path::PathBuf,
    process::Command,
};

pub fn home() -> PathBuf {
    env::var_os("HOME").map(PathBuf::from).unwrap_or_default()
}
pub fn history() -> PathBuf {
    env::var_os("CHATSH_HISTORY")
        .map(PathBuf::from)
        .unwrap_or_else(|| home().join(".chatsh_history"))
}
pub fn quote(s: &str) -> String {
    if !s.is_empty()
        && s.chars()
            .all(|c| c.is_ascii_alphanumeric() || "_@%+=:,./-".contains(c))
    {
        s.into()
    } else {
        format!("'{}'", s.replace('\'', "'\"'\"'"))
    }
}
pub fn gated(s: &str) -> bool {
    let words: Vec<_> = s.split_whitespace().collect();
    let w = if matches!(words.first(), Some(&"aum" | &"AUM")) {
        &words[1..]
    } else {
        &words[..]
    };
    matches!(
        w.first().map(|x| x.to_ascii_lowercase()).as_deref(),
        Some("rm" | "kill" | "mv" | "cp" | "confirm")
    ) || w.starts_with(&["git", "commit"])
}
fn aliases() -> BTreeMap<String, String> {
    let mut m = BTreeMap::from([
        ("SU".into(), "/t max".into()),
        ("SU!".into(), "/t ultra".into()),
        ("exit".into(), "/t high".into()),
    ]);
    let root = env::var_os("AUM_ROOT")
        .or_else(|| env::var_os("CHATSH_ROOT"))
        .map(PathBuf::from)
        .unwrap_or_else(|| env::current_dir().unwrap_or_default());
    let path = env::var_os("AUM_ALIASES")
        .map(PathBuf::from)
        .unwrap_or_else(|| root.join("local/aliases"));
    for line in fs::read_to_string(path).unwrap_or_default().lines() {
        if let Some(word) = line.trim().strip_prefix("unalias ") {
            m.remove(word);
        }
        if let Some((word, value)) = line
            .trim()
            .strip_prefix("alias ")
            .and_then(|l| l.split_once("='"))
        {
            if let Some(value) = value.strip_suffix('\'') {
                let v = value.replace("'\\''", "'");
                if !gated(&v)
                    && !matches!(
                        word,
                        "." | ".." | "..." | "q" | "d" | "//" | "Public" | "case"
                    )
                {
                    m.insert(word.into(), v);
                }
            }
        }
    }
    m
}
fn which(w: &str) -> bool {
    env::var_os("PATH").is_some_and(|p| {
        env::split_paths(&p).any(|p| {
            let path = p.join(w);
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                path.metadata()
                    .is_ok_and(|m| m.is_file() && m.permissions().mode() & 0o111 != 0)
            }
            #[cfg(not(unix))]
            {
                path.is_file()
            }
        })
    })
}
const ONLY: &[&str] = &[
    "def", "DEF", "summary", "SUMMARY", "HUD", "hud", "SKILL", "skill", "MORE", "HELP", "NEXT",
    "DIFF", "SPEC", "LOG", "DAY", "PS", "EL", "UNDO", "TASKS", "pr", "DERIVE?", "ADOPT", "RESTART",
    "C", ")))",
];
const BUILTINS: &[&str] = &[
    "cd", "echo", "export", "pwd", "printf", "test", "true", "false", "type", "unset", "source",
    ".", "set",
];
const VOCAB: &[&str] = &[
    "LS", "RG", "TOP", "TIME", "STATUS", "TAG", "DF", "WC", "SHOW", "HISTORY", "ls", "rg", "top",
    "time", "status", "tag", "df", "wc", "show", "history", "PS", "CAT", "MAN", "DATE", "LESS",
    "GREP", "HIST", "T", "a", "d", "n", "q", "s", "git", "find", "du", "cd", "confirm",
];
// Ratcliff/Obershelp matching, including Python's lexicographic tie break.
fn matching(a: &[char], b: &[char]) -> usize {
    let mut best = (0, 0, 0);
    for i in 0..a.len() {
        for j in 0..b.len() {
            let n = a[i..]
                .iter()
                .zip(&b[j..])
                .take_while(|(x, y)| x == y)
                .count();
            if n > best.0 {
                best = (n, i, j);
            }
        }
    }
    let (n, i, j) = best;
    if n == 0 {
        0
    } else {
        n + matching(&a[..i], &b[..j]) + matching(&a[i + n..], &b[j + n..])
    }
}
pub fn similarity(a: &str, b: &str) -> f64 {
    let a: Vec<_> = a.chars().collect();
    let b: Vec<_> = b.chars().collect();
    2.0 * matching(&a, &b) as f64 / (a.len() + b.len()).max(1) as f64
}
fn guess(w: &str) -> String {
    let a = aliases();
    VOCAB
        .iter()
        .copied()
        .chain(a.keys().map(String::as_str))
        .max_by(|x, y| similarity(x, w).total_cmp(&similarity(y, w)).then(x.cmp(y)))
        .unwrap_or("HELP")
        .into()
}
#[derive(Debug, Clone)]
pub struct Translation {
    pub bash: String,
    pub gated: bool,
}
impl Translation {
    pub fn show(&self) -> String {
        format!(
            "→ {}{}",
            self.bash,
            if self.gated {
                format!("   [gated: type: confirm {}]", self.bash)
            } else {
                String::new()
            }
        )
    }
}
pub fn translate(line: &str) -> Result<Translation, String> {
    let original = line.trim();
    let mut s = original.to_string();
    let a = aliases();
    let mut seen = Vec::new();
    for _ in 0..5 {
        let (head, rest) = s.split_once(' ').unwrap_or((&s, ""));
        if seen.contains(&head.to_string()) {
            break;
        }
        if let Some(v) = a.get(head) {
            seen.push(head.into());
            s = format!("{v} {}", rest.trim()).trim().into()
        } else {
            break;
        }
    }
    let t: Vec<_> = s.split_whitespace().collect();
    let Some(&w) = t.first() else {
        return Err("FAIL · aumsh · empty line".into());
    };
    let args = &t[1..];
    let b = if w == "/t" {
        return Err(format!(
            "FAIL · {original} · agent directive (aum), no bash form"
        ));
    } else if w == "git" && args.first() == Some(&"st") {
        format!(
            "git status --short --branch{}",
            args[1..]
                .iter()
                .map(|x| format!(" {}", quote(x)))
                .collect::<String>()
        )
    } else if w == "find" && args.len() == 1 {
        format!(
            "find . -name .git -prune -o -name {} -print",
            quote(args[0])
        )
    } else if w == "du" && args.len() <= 1 {
        format!(
            "du -sk {}/*/ | sort -rn | head -5",
            quote(args.first().unwrap_or(&"."))
        )
    } else if ONLY.contains(&w) {
        return Err(format!(
            "FAIL · {w} · aum word, no bash form (run it in aum)"
        ));
    } else if BUILTINS.contains(&w) || (w == w.to_lowercase() && which(w)) {
        s
    } else {
        let (head, first) = w.split_once(':').unwrap_or((w, ""));
        let head = head.trim_end_matches('?').to_uppercase();
        let mut a = vec![];
        if !first.is_empty() {
            a.push(first)
        }
        a.extend(args);
        let q = a
            .iter()
            .map(|x| quote(x.trim_end_matches('?')))
            .collect::<Vec<_>>()
            .join(" ");
        match head.as_str() {
            "LS" => format!("ls -p {q}"),
            "RG" | "GREP" => format!("rg -n -i {q} ."),
            "TOP" | "T" => "cat /proc/loadavg; free -m".into(),
            "TIME" | "DATE" => "date".into(),
            "STATUS" | "S" => "git status --short --branch".into(),
            "TAG" => "git tag -l".into(),
            "DF" => "df -h; du -sh".into(),
            "WC" => format!("wc -lw {q}"),
            "SHOW" | "CAT" => format!("cat {q}"),
            "HISTORY" | "HIST" => format!(
                "tail -n {} {}",
                a.first()
                    .filter(|v| v.chars().all(|c| c.is_ascii_digit()))
                    .unwrap_or(&"20"),
                quote(&history().to_string_lossy())
            ),
            _ => {
                return Err(format!(
                    "FAIL · aumsh: {w}: command not found · guess: {}",
                    guess(w)
                ))
            }
        }
        .replace("  ", " ")
        .trim()
        .into()
    };
    Ok(Translation {
        gated: gated(&b),
        bash: b,
    })
}
pub fn execute(t: &Translation) -> String {
    let b = &t.bash;
    let words: Vec<_> = b.split_whitespace().collect();
    if words.first() == Some(&"cd") && words.len() <= 2 {
        let dir = words.get(1).copied().unwrap_or("~");
        let p = if dir == "~" {
            home()
        } else if let Some(d) = dir.strip_prefix("~/") {
            home().join(d)
        } else {
            PathBuf::from(dir)
        };
        return match env::set_current_dir(p) {
            Ok(()) => format!(
                "OK · cd {}",
                env::current_dir().unwrap_or_default().display()
            ),
            Err(e) => format!("FAIL · cd · {e}"),
        };
    }
    match Command::new("bash").args(["-c", b]).output() {
        Ok(o) => {
            let mut body = o.stdout;
            body.extend(o.stderr);
            let body = String::from_utf8_lossy(&body);
            let result = if o.status.success() {
                "OK".into()
            } else {
                format!("FAIL {}", o.status.code().unwrap_or(1))
            };
            format!(
                "{result} · {b}{}",
                if body.trim_end_matches('\n').is_empty() {
                    String::new()
                } else {
                    format!("\n{}", body.trim_end_matches('\n'))
                }
            )
        }
        Err(e) => format!("FAIL · {b} · {e}"),
    }
}
pub fn append_history(var: &str, default: &str, line: &str) {
    let p = env::var_os(var)
        .map(PathBuf::from)
        .unwrap_or_else(|| home().join(default));
    if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(p) {
        let _ = writeln!(f, "{line}");
    }
}
pub fn repl() -> i32 {
    let mut pending: Option<Translation> = None;
    let stdin = io::stdin();
    let tty = stdin.is_terminal();
    loop {
        if tty {
            print!("aumsh> ");
            let _ = io::stdout().flush();
        }
        let mut l = String::new();
        if stdin.read_line(&mut l).unwrap_or(0) == 0 {
            return 0;
        }
        let s = l.trim();
        if !s.is_empty() {
            append_history("AUM_HISTFILE", ".aum_history", s)
        }
        if matches!(s, "q" | "Q" | ")))") {
            println!("OK · bye");
            return 0;
        }
        if s == "d" {
            println!(
                "{}",
                pending
                    .take()
                    .map(|p| format!("- {}", p.bash))
                    .unwrap_or_else(|| "PARTIAL · d · nothing pending".into())
            );
            continue;
        }
        if s.is_empty() || s == "." || s.starts_with("confirm ") {
            if let Some(p) = &pending {
                if p.gated && s.strip_prefix("confirm ").map(str::trim) != Some(p.bash.as_str()) {
                    println!("FAIL · gated · type: confirm {}", p.bash);
                    continue;
                }
                println!("{}", execute(p));
                pending = None;
            } else {
                println!("PARTIAL · aumsh · nothing pending")
            }
            continue;
        }
        match translate(s) {
            Ok(t) => {
                println!("{}", t.show());
                pending = Some(t)
            }
            Err(e) => {
                println!("{e}");
                pending = None
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn translation_and_gating() {
        let t = translate("git st -v").unwrap();
        assert_eq!(t.bash, "git status --short --branch -v");
        assert!(!t.gated);
        for line in ["rm file", "kill 1", "mv a b", "cp a b", "git commit -m x"] {
            assert!(gated(line), "{line}");
        }
        assert!(translate("git commit -m x").unwrap().gated);
        assert!(translate("def WORD").is_err());
    }
    #[test]
    fn quoting_and_similarity() {
        assert_eq!(quote("two words"), "'two words'");
        assert_eq!(quote("x'y"), "'x'\"'\"'y'");
        assert!(similarity("summary", "summry") > 0.8);
    }
}
