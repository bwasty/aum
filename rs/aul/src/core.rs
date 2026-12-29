use crate::{am, board, shell, VERSION};
use std::{
    env, fs,
    io::{self, IsTerminal, Write},
    path::{Path, PathBuf},
    process::Command,
};

pub fn root() -> PathBuf {
    env::var_os("AUM_ROOT")
        .or_else(|| env::var_os("CHATSH_ROOT"))
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            let p = shell::home().join(".codex/skills/aum/aum-data");
            if p.is_dir() {
                p
            } else {
                PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../aum/aum-data")
            }
        })
}
fn private_path() -> PathBuf {
    env::var_os("AUM_LOCAL")
        .map(PathBuf::from)
        .unwrap_or_else(|| private_home().join("words.md"))
}
pub fn private_home() -> PathBuf {
    env::var_os("AUM_HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            env::var_os("XDG_CONFIG_HOME")
                .map(PathBuf::from)
                .unwrap_or_else(|| shell::home().join(".config"))
                .join("aum")
        })
}
pub(crate) fn read(name: &str) -> String {
    fs::read_to_string(root().join(name)).unwrap_or_else(|_| {
        if env::var_os("AUM_ROOT").is_some() || env::var_os("CHATSH_ROOT").is_some() {
            return String::new();
        }
        match name {
            "words.md" => include_str!("../../../aum/aum-data/words.md").into(),
            "grammar.md" => include_str!("../../../aum/aum-data/grammar.md").into(),
            "spec.md" => include_str!("../../../aum/aum-data/spec.md").into(),
            "dictionary.md" => include_str!("../../../aum/aum-data/dictionary.md").into(),
            "resolution.md" => include_str!("../../../aum/aum-data/resolution.md").into(),
            "vocabularies.md" => include_str!("../../../aum/aum-data/vocabularies.md").into(),
            "am.md" => include_str!("../../../aum/aum-data/am.md").into(),
            _ => String::new(),
        }
    })
}
fn date(fmt: &str) -> String {
    Command::new("date")
        .arg(fmt)
        .output()
        .ok()
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
        .unwrap_or_default()
}
fn page_size() -> usize {
    env::var("CHATSH_PAGE")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(8)
}
fn cut(s: &str, n: usize) -> String {
    if s.chars().count() > n {
        format!(
            "{}…",
            s.chars().take(n.saturating_sub(1)).collect::<String>()
        )
    } else {
        s.into()
    }
}
fn more_path() -> PathBuf {
    let mut p = shell::history().into_os_string();
    p.push(".more");
    p.into()
}
fn page(first: Vec<String>, rest: Vec<String>, short: bool) -> String {
    let rest: Vec<_> = rest
        .into_iter()
        .skip_while(|x| x.trim().is_empty())
        .collect();
    let mut result = first.join("\n");
    if !rest.is_empty() {
        let _ = fs::write(more_path(), rest.join("\n") + "\n");
        result += &format!(
            "\n… (+{}{} · MORE)",
            rest.len(),
            if short { "" } else { " lines" }
        )
    }
    result
}
pub(crate) fn normal_page(head: &str, body: &str) -> String {
    let l: Vec<_> = body.lines().map(str::to_string).collect();
    let n = l.len().min(page_size());
    let mut first = vec![head.into()];
    first.extend_from_slice(&l[..n]);
    let rest = &l[n..];
    if rest.is_empty() {
        first.join("\n")
    } else {
        let _ = fs::write(more_path(), rest.join("\n") + "\n");
        format!("{}\n… (+{} lines · MORE)", first.join("\n"), rest.len())
    }
}
fn field<'a>(s: &'a str, f: &str) -> &'a str {
    s.lines()
        .find_map(|l| {
            l.strip_prefix(f)
                .and_then(|s| s.strip_prefix(':'))
                .map(str::trim)
        })
        .unwrap_or("?")
}
fn dict() -> (&'static str, String) {
    for (v, f) in [("v1", "dictionary.md"), ("v0", "dictionary-v0.md")] {
        let s = read(f);
        if !s.is_empty() {
            return (v, s);
        }
    }
    ("?", String::new())
}
fn dict_rows(s: &str) -> Vec<Vec<&str>> {
    s.lines()
        .filter(|l| l.starts_with('|'))
        .map(|l| {
            l.trim_matches('|')
                .split('|')
                .map(str::trim)
                .collect::<Vec<_>>()
        })
        .filter(|r| r.len() >= 3 && r[0].parse::<usize>().is_ok())
        .collect()
}
fn words(s: &str) -> Vec<(usize, Vec<String>, String, String)> {
    s.lines()
        .enumerate()
        .filter_map(|(i, l)| {
            let l = l
                .trim_start()
                .strip_prefix("- **")
                .or_else(|| l.trim_start().strip_prefix("**"))?;
            let (name, meaning) = l.split_once("**")?;
            let names = name
                .split(" / ")
                .map(|x| x.trim().trim_matches('`').to_string())
                .collect();
            Some((
                i + 1,
                names,
                name.into(),
                if meaning.starts_with(" (private,") {
                    meaning
                        .split_once("\"): ")
                        .map(|(_, x)| x)
                        .unwrap_or(meaning)
                        .to_string()
                } else {
                    meaning.trim_start_matches(':').trim().into()
                },
            ))
        })
        .collect()
}
#[derive(Clone)]
struct Form {
    head: String,
    label: String,
    lines: Vec<(usize, String, Vec<String>)>,
}
fn forms(s: &str) -> Vec<Form> {
    let mut out = Vec::<Form>::new();
    let mut active = false;
    let mut depth = 0;
    let mut cur: Option<Form> = None;
    for (i, line) in s.lines().enumerate() {
        if line.trim() == "```lisp" {
            active = true;
            continue;
        }
        if active && line.trim() == "```" {
            break;
        }
        if !active {
            continue;
        }
        let mut tokens = Vec::new();
        let mut atom = String::new();
        let mut in_string = false;
        let mut comment = String::new();
        let mut start = false;
        let mut end = false;
        for (j, c) in line.char_indices() {
            if in_string {
                if c == '"' {
                    in_string = false;
                    tokens.push(std::mem::take(&mut atom));
                } else {
                    atom.push(c)
                }
                continue;
            }
            if c == ';' {
                comment = line[j + 1..].trim().into();
                break;
            }
            if c == '"' {
                in_string = true;
                continue;
            }
            if c == '(' || c == ')' || c.is_whitespace() {
                if !atom.is_empty() {
                    tokens.push(std::mem::take(&mut atom))
                }
                if c == '(' {
                    depth += 1;
                    if depth == 2 {
                        start = true
                    }
                }
                if c == ')' {
                    depth -= 1;
                    if depth == 1 {
                        end = true
                    }
                }
            } else {
                atom.push(c)
            }
        }
        if !atom.is_empty() {
            tokens.push(atom)
        }
        if start {
            cur = Some(Form {
                head: tokens.first().cloned().unwrap_or_default(),
                label: String::new(),
                lines: Vec::new(),
            })
        }
        if let Some(f) = &mut cur {
            if f.label.is_empty() {
                let w = comment.split_whitespace().next().unwrap_or("");
                if matches!(w, "his" | "mine" | "local") {
                    f.label = w.into()
                }
            }
            f.lines.push((i + 1, line.into(), tokens));
        }
        if end {
            if let Some(f) = cur.take() {
                out.push(f)
            }
        }
    }
    if let Some(f) = cur {
        out.push(f)
    }
    out
}
fn summary(arg: &str) -> String {
    if !arg.is_empty() && arg != "--all" {
        return format!("FAIL · summary {arg} · summary [--all]");
    }
    let (b, _, tickets) = board::read();
    let spec = read("spec.md");
    let gram = read("grammar.md");
    let (v, d) = dict();
    let dn = dict_rows(&d).len();
    let tops = board::top(&tickets);
    let sv = field(&spec, "Version");
    let gv = field(&gram, "Version");
    let code = if !spec.is_empty() && !gram.is_empty() && !d.is_empty() {
        "OK"
    } else {
        "PARTIAL"
    };
    let head = format!(
        "{code} · aum · spec-v4 {sv} · grammar {gv} · dict {v} {dn} · TOP PRIO {}",
        tops.len()
    );
    let f = forms(&gram);
    let count = |label: &str| f.iter().filter(|x| x.label == label).count();
    let local = count("local");
    let task = if let Some((p, src)) = &b {
        format!("{src} · {}", board::shown(p))
    } else {
        "none here (TOP · NEXT · TASKS: ask the tracker; TASKS starter)".into()
    };
    let gl = words(&read("words.md")).len();
    let mut rest = vec![
        if spec.is_empty() {
            "spec-v4     missing (spec.md)".into()
        } else {
            format!("spec-v4     {sv:7}spec.md")
        },
        if gram.is_empty() {
            "grammar     missing (grammar.md)".into()
        } else {
            format!(
                "grammar     {gv:7}{} · {} entries: {} yours · {} proposed · {} unlabelled{}",
                field(&gram, "Status"),
                f.len(),
                count("his"),
                count("mine"),
                count(""),
                if local > 0 {
                    format!(" · {local} local")
                } else {
                    String::new()
                }
            )
        },
        if d.is_empty() {
            "dictionary  none yet (primary-dictionary-v0/v1.md)".into()
        } else {
            format!("dictionary  {v:7}{dn} entries (candidates; definitions only by your word)")
        },
        if gl == 0 {
            "glossary    missing (words.md)".into()
        } else {
            format!("glossary    {gl} entries")
        },
        cut(&format!("tasks       {task}"), 76),
    ];
    if b.is_some() {
        for (i, t) in tops.iter().enumerate() {
            rest.push(cut(
                &format!(
                    "{}#{} {}",
                    if i == 0 {
                        "TOP PRIO    "
                    } else {
                        "            "
                    },
                    t.id,
                    t.title
                ),
                76,
            ))
        }
        if tops.is_empty() {
            rest.push("TOP PRIO    none".into())
        }
    }
    rest.push(cut(&format!("root        {}", root().display()), 76));
    if arg == "--all" {
        return format!("{head}\n{}", rest.join("\n"));
    }
    let top = tops
        .first()
        .map(|t| format!("TOP         #{} {}", t.id, t.title))
        .unwrap_or_else(|| {
            if b.is_some() {
                "TOP         no open TOP PRIO task".into()
            } else {
                "TOP         no TASKS.md here (ask the tracker)".into()
            }
        });
    page(vec![head, cut(&top, 76)], rest, false)
}
pub fn hud() -> String {
    let (_, _, t) = board::read();
    let (v, d) = dict();
    let top = board::top(&t)
        .first()
        .map(|t| format!("#{} {}", t.id, t.title))
        .unwrap_or_else(|| "–".into());
    format!(
        "{} · reg – · dict {} {}/100 · TOP {top}",
        date("+%H:%M"),
        if v == "?" { "–" } else { v },
        dict_rows(&d).len()
    )
}
type Hit = (usize, String, String);
fn definition_hits(w: &str) -> (Vec<Hit>, [usize; 4], std::collections::BTreeSet<String>) {
    let mut hits: Vec<(usize, String, String)> = Vec::new();
    let mut counts = [0; 4];
    let mut alt = std::collections::BTreeSet::new();
    let private = fs::read_to_string(private_path()).unwrap_or_default();
    let public = read("words.md");
    for (index, data) in [(0, &private), (1, &public)] {
        for (line, names, name, meaning) in words(data) {
            alt.extend(
                names
                    .iter()
                    .filter(|x| x.eq_ignore_ascii_case(w) && *x != w)
                    .cloned(),
            );
            if !names.iter().any(|x| x == w) {
                continue;
            }
            counts[index] += 1;
            let (step, tier, src) = if index == 0 {
                (
                    2,
                    if data.lines().take(line).fold(false, |hidden, l| {
                        if l.trim().starts_with("<PRIVATE") {
                            true
                        } else if l.trim() == "PRIVATE>" {
                            false
                        } else {
                            hidden
                        }
                    }) {
                        "private (never shared)"
                    } else {
                        "private (yours; pr shares it)"
                    },
                    board::shown(&private_path()),
                )
            } else {
                let (s, t) =
                    if matches!(w, "." | ".." | "..." | "d" | "q" | "//" | "Public" | "case") {
                        (1, "core (fixed for everyone)")
                    } else if meaning.contains("(proposal)")
                        || meaning.to_lowercase().contains("status: proposed")
                    {
                        (6, "proposal")
                    } else {
                        (3, "public")
                    };
                (s, t, "words.md".to_string())
            };
            hits.push((
                step,
                format!("{src}:{line} · {tier} · resolve {step}"),
                format!("**{name}** {meaning}"),
            ))
        }
    }
    for f in forms(&read("grammar.md")) {
        for (n, line, tokens) in f.lines {
            if !tokens.iter().any(|t| t == w) {
                continue;
            }
            counts[2] += 1;
            let (step, tier) = match f.label.as_str() {
                "his" => (3, "public"),
                "mine" => (6, "proposal"),
                "local" => (8, "grammar"),
                _ => (8, "grammar"),
            };
            let loc = if f.head == w {
                String::new()
            } else {
                format!(" in ({} …)", f.head)
            };
            hits.push((
                step,
                format!(
                    "grammar.md:{n}{loc} · {tier}{}",
                    if step < 8 {
                        format!(" · resolve {step}")
                    } else {
                        String::new()
                    }
                ),
                line,
            ));
        }
    }
    let (v, d) = dict();
    for r in dict_rows(&d) {
        if r[1].eq_ignore_ascii_case(w) && r[1] != w {
            alt.insert(r[1].into());
        }
        if r[1] != w {
            continue;
        }
        counts[3] += 1;
        let step = if r.contains(&"AUM") {
            if r.last().unwrap_or(&"").contains("his") {
                3
            } else {
                6
            }
        } else {
            5
        };
        let name = if v == "v0" {
            "dictionary-v0.md"
        } else {
            "dictionary.md"
        };
        hits.push((
            step,
            format!("{name} #{} · public · resolve {step}", r[0]),
            format!("| {} |", r[1..].join(" | ")),
        ))
    }
    (hits, counts, alt)
}
fn define(w: &str) -> String {
    if w.is_empty() {
        return "FAIL · def · needs a word: def WORD (case-sensitive)".into();
    }
    let (mut hits, counts, alt) = definition_hits(w);
    let c = format!(
        "{}words.md {} · grammar.md {} · dictionary {}",
        if counts[0] > 0 {
            format!("private {} · ", counts[0])
        } else {
            String::new()
        },
        counts[1],
        counts[2],
        counts[3]
    );
    if hits.is_empty() {
        return format!(
            "PARTIAL · def {w} · no hits ({c}){}",
            if alt.is_empty() {
                String::new()
            } else {
                format!(
                    "\nother case: {} (case carries meaning; def {})",
                    alt.iter().cloned().collect::<Vec<_>>().join(", "),
                    alt.first().unwrap()
                )
            }
        );
    }
    hits.sort_by_key(|h| h.0);
    let n = hits.len();
    let (_, head, body) = &hits[0];
    let mut more = Vec::new();
    for (_, h, b) in &hits[1..] {
        more.extend([String::new(), h.clone(), b.clone()])
    }
    page(
        vec![
            format!(
                "OK · def {w} · {n} hit{} ({c})",
                if n > 1 { "s" } else { "" }
            ),
            String::new(),
            head.clone(),
            body.clone(),
        ],
        more,
        false,
    )
}
const BOARD_HINT: &str =
    "no TASKS.md here (agent: ask the tracker for my open tickets, most important first)";
/// Render the session's ranked board without changing the state of MORE.
pub fn tasks_preview(cwd: &Path) -> String {
    let path = env::var_os("AUM_TASKS")
        .map(|path| cwd.join(path))
        .or_else(|| {
            let project = cwd
                .ancestors()
                .find(|dir| dir.join(".git").exists())
                .unwrap_or(cwd);
            cwd.ancestors()
                .take_while(|dir| dir.starts_with(project))
                .map(|dir| dir.join("TASKS.md"))
                .find(|path| path.is_file())
        });
    let Some(path) = path else {
        return "No TASKS.md in this directory or project.".into();
    };
    match fs::read_to_string(&path) {
        Ok(text) => ranked_tasks(&board::parse(&text), false),
        Err(error) => format!("Could not read {}: {error}", board::shown(&path)),
    }
}

fn tasks(s: &str) -> String {
    tasks_view(s, true)
}

fn tasks_view(s: &str, watch: bool) -> String {
    if matches!(s, "tasks starter" | "TASKS starter") {
        let t = read("TASKS.starter.md");
        let text = if t.is_empty() {
            include_str!("../../../aum/aum-data/TASKS.starter.md").into()
        } else {
            t
        };
        return normal_page(
            "OK · TASKS starter",
            &format!(
                "starter list (no board; your own: TASKS.md) · {} lines\n{}",
                text.lines().count(),
                text.trim_end()
            ),
        );
    }

    let (path, text, t) = board::read();
    let w = s.split_whitespace().next().unwrap_or("");
    let id = s.split_whitespace().last().filter(|x| x.starts_with('#'));
    let label = if let Some(id) = id {
        id
    } else {
        match w {
            "t" | "T" | "TOP" => "TOP",
            "n" | "next" | "NEXT" => "NEXT",
            _ => "TASKS",
        }
    };
    let Some((p, _)) = path else {
        return format!("PARTIAL · {label} · {BOARD_HINT}");
    };
    if let Some(id) = id {
        if let Some(ticket) = t.iter().find(|t| t.id.eq_ignore_ascii_case(&id[1..])) {
            let mut body = text
                .lines()
                .skip(ticket.start)
                .take(ticket.end - ticket.start)
                .collect::<Vec<_>>();
            while body.last().is_some_and(|x| x.trim().is_empty()) {
                body.pop();
            }
            return format!(
                "OK · {id} · {}:{} · {} lines\n{}",
                board::shown(&p),
                ticket.start + 1,
                body.len(),
                body.join("\n")
            );
        }
        return format!("FAIL · {s} · no such ticket in {}", board::shown(&p));
    }
    if label == "TOP" || label == "NEXT" {
        let mut ts = board::top(&t);
        ts.extend(
            t.iter()
                .filter(|x| !x.closed && !x.top && x.level == 1 && x.tier != 3),
        );
        if ts.is_empty() {
            return format!("OK · {label}\nnothing open");
        }
        let lines: Vec<_> = ts
            .iter()
            .map(|t| {
                if label == "TOP" {
                    format!("#{} {}", t.id, cut(&t.title, 70))
                } else {
                    format!("#{} · next · {}", t.id, cut(&t.title, 60))
                }
            })
            .collect();
        let mut first = vec![format!("OK · {label}"), lines[0].clone()];
        if label == "NEXT" {
            first.push("⏎ .".into())
        }
        return page(first, lines[1..].to_vec(), label == "NEXT");
    }
    let args = s.split_whitespace().skip(1).collect::<Vec<_>>();
    if args == ["--raw"] {
        return normal_page(
            "OK · TASKS --raw",
            &format!(
                "{} · {} lines\n{text}",
                board::shown(&p),
                text.lines().count()
            ),
        );
    }
    if args.first() == Some(&"--watch") {
        if !watch || !io::stdout().is_terminal() {
            return "FAIL · TASKS --watch · needs a terminal (aum tasks shows one screen)".into();
        }
        let sec = args
            .get(1)
            .and_then(|v| v.parse::<f64>().ok())
            .unwrap_or(10.0);
        if sec.is_finite() && sec > 0.0 {
            loop {
                print!("\x1b[H\x1b[2J]{}", tasks("tasks"));
                let _ = io::stdout().flush();
                std::thread::sleep(std::time::Duration::from_secs_f64(sec))
            }
        }
    }
    if !args.is_empty() {
        return format!("FAIL · {s} · TASKS [#N | --watch [SECONDS] | --raw | starter]");
    }
    ranked_tasks(&t, true)
}

fn ranked_tasks(tickets: &[board::Ticket], paginate: bool) -> String {
    let rows = board::ranked(tickets);
    let cols = env::var("COLUMNS")
        .ok()
        .and_then(|x| x.parse().ok())
        .unwrap_or(76);
    let n = env::var("LINES")
        .ok()
        .and_then(|x| x.parse::<usize>().ok())
        .map(|x| x.saturating_sub(3).max(5))
        .unwrap_or_else(page_size);
    let mut h = format!("OK · TASKS · {} NOT DONE", rows.len());
    for (i, l) in board::TIERS.iter().enumerate() {
        let n = rows.iter().filter(|t| t.tier == i).count();
        if n > 0 {
            h += &format!(" · {l} {n}")
        }
    }
    let lines: Vec<_> = rows
        .iter()
        .map(|t| {
            cut(
                &format!("{:<7} #{:<4} {}", board::TIERS[t.tier], t.id, t.title),
                cols,
            )
        })
        .collect();
    let n = n.min(lines.len());
    let mut first = vec![cut(&h, cols)];
    first.extend_from_slice(&lines[..n]);
    if rows.is_empty() {
        first.push("nothing open".into())
    }
    if paginate {
        page(first, lines[n..].to_vec(), false)
    } else {
        first.extend_from_slice(&lines[n..]);
        first.join("\n")
    }
}
fn help(word: &str) -> String {
    let meaning=match word{"version"=>"the installed skill version, from aum/VERSION (aum version or aum VERSION)","am"=>"K-inspired dense core: am expand LINE shows AU/M form; am prims lists primitives; am cheat shows cheat sheet","summary"=>"one screen: spec-v4, grammar, dictionary, glossary, TOP PRIO tasks (first line = summary)",_=>""};
    if !meaning.is_empty() {
        return format!("OK · HELP {word}\n{word} is an aum word in ‘aum.py’.\n\n{meaning}");
    }
    if word.is_empty() {
        return page(
            vec![
                "OK · HELP".into(),
                "keys: a=add d=drop n=next q=quit s=status".into(),
                "<cmd>? = dry run · q = quit · SHOW:spec = one word".into(),
                "aum: summary def HUD C )))".into(),
            ],
            vec!["HELP WORD · MORE lists commands".into()],
            false,
        );
    }
    let ws = words(&read("words.md"));
    if let Some((line, _, _, meaning)) =
        ws.iter().find(|(_, ns, _, _)| ns.iter().any(|w| w == word))
    {
        return format!("OK · HELP\n{word} is a term in ‘words.md’ (line {line}).\n\n{meaning}");
    }
    let near = ws
        .iter()
        .flat_map(|(_, n, _, _)| n)
        .max_by(|a, b| shell::similarity(word, a).total_cmp(&shell::similarity(word, b)))
        .filter(|n| shell::similarity(word, n) >= 0.6);
    format!(
        "PARTIAL · HELP\n{word}: no command, key or glossary term · {}",
        near.map(|n| format!("did you mean {n}?"))
            .unwrap_or_else(|| "HELP · MORE lists commands".into())
    )
}
fn skill() -> String {
    let first = [
        "OK · SKILL · aum",
        "lookup  core > private > public > man (2-4 letters) > loanword > proposal > accepted",
        "dwim    1-3 AUM words: act on the best reversible reading, name it in one line",
        "⏎       Enter or . runs the suggested next command",
        "marks   alone: . approve · .. double · ... triple, the item just before",
        "gate    public or irreversible: confirm in words; marks never replace words",
        "words   status (git) · summary (AUM) · def WORD · NEXT · TOP · MORE · HELP",
    ];
    let rest=["case    case carries meaning; UPPERCASE marks command intent, grants no privilege","d       drop: undo the last item you added (Factor drop)","TOP     top per page: show one, the rest via MORE","q       quit","//      aside: the line is for the agent, not for aum","define  WORD -> meaning: a private word in ~/.config/aum/words.md; def shows it first","pr      pr WORD: share a private word as a draft PR (shows the diff, asks y/N; never <PRIVATE)","tiers   core (fixed: . .. ... d q // Public case) · private (yours) · public · proposal · accepted","RESTART recover handoff and current state after a break; check usage; resume next authorized action when available; no paid extra usage","agent   other lines (2+ words): $AUM_AGENT / claude -p / codex exec, one turn","spec    aum-data/spec.md, resolution.md, grammar.md (Lisp form)"];
    page(
        first.iter().map(|s| s.to_string()).collect(),
        rest.iter().map(|s| s.to_string()).collect(),
        false,
    )
}
fn status(w: &str, arg: &str) -> String {
    if !arg.is_empty() {
        return "FAIL · STATUS\nSTATUS takes no arguments".into();
    }
    match Command::new("git")
        .args(["status", "--short", "--branch"])
        .output()
    {
        Ok(o) => {
            let code = if o.status.success() { "OK" } else { "FAIL" };
            let data = if o.status.success() {
                o.stdout
            } else {
                o.stderr
            };
            format!(
                "{code} · {}\n{}",
                if w == "s" { "s → STATUS" } else { "STATUS" },
                String::from_utf8_lossy(&data)
                    .lines()
                    .filter(|l| !l.starts_with("git: warning: confstr() failed with code 5:"))
                    .collect::<Vec<_>>()
                    .join("\n")
                    .trim_end()
            )
        }
        Err(e) => format!("FAIL · STATUS\n{e}"),
    }
}
pub fn dispatch(line: &str) -> String {
    dispatch_with(line, false)
}

/// Resolve a command without invoking the one-shot agent.
pub fn dispatch_local(line: &str) -> Option<String> {
    let output = dispatch_with(line, true);
    (!output.is_empty()).then_some(output)
}

fn dispatch_with(line: &str, local: bool) -> String {
    let raw = line.trim();
    let expanded = if let Some(global) = raw.strip_prefix('!') {
        global.to_string()
    } else {
        shell::expand_alias(raw)
    };
    let line = expanded.trim();
    if line.is_empty() {
        return "PARTIAL · aum · empty line".into();
    }
    if am::is_am_line(line) {
        let expanded = match am::expand(line) {
            Ok(x) => x,
            Err(e) => return format!("FAIL · am · {e}"),
        };
        let mut out = format!("am · {line} → {expanded}");
        if let Ok(ins) = am::parse(line) {
            for i in ins {
                if i.fold {
                    let mut last = dispatch_with(&i.command, local);
                    let mut iterations = 1;
                    while iterations < 20 {
                        let next = dispatch_with(&i.command, local);
                        iterations += 1;
                        if next == last {
                            break;
                        }
                        last = next;
                    }
                    out += &format!("\n{} /fold ({iterations} iterations)\n{last}", i.command);
                } else {
                    out += &format!("\n{}", dispatch_with(&i.command, local));
                }
            }
        }
        return out;
    }
    if line.starts_with(";;") {
        return format!("FAIL · {} · not found", am::unescape_literal(line));
    }
    if let Some((w, m)) = line.split_once(" -> ") {
        if !w.contains(char::is_whitespace)
            && !w.is_empty()
            && !m.is_empty()
            && !matches!(w, "." | ".." | "..." | "d" | "q" | "//" | "Public" | "case")
        {
            let path = private_path();
            let dir = path
                .parent()
                .unwrap_or(std::path::Path::new("."))
                .to_path_buf();
            let existing=match fs::read_to_string(&path){
                Ok(x)=>x,
                Err(e) if e.kind()==io::ErrorKind::NotFound=>"# Your private words (aum; every agent and the CLI read them; `pr WORD` shares one)\n\n".into(),
                Err(e)=>return format!("FAIL · define {w} · {e}")
            };
            let escaped = line.replace('\\', "\\\\").replace('"', "\\\"");
            let new = format!(
                "- **{w}** (private, {}, verbatim \"{escaped}\"): {m}",
                date("+%Y-%m-%d %H:%M")
            );
            let at: Vec<_> = words(&existing)
                .iter()
                .filter(|(_, names, _, _)| names.iter().any(|name| name == w))
                .map(|(n, _, _, _)| n - 1)
                .collect();
            let mut lines: Vec<String> = existing.lines().map(str::to_string).collect();
            if let Some(first) = at.first() {
                lines[*first] = new;
                for i in at.iter().skip(1).rev() {
                    lines.remove(*i);
                }
            } else {
                lines.push(new)
            }
            let output = lines.join("\n") + "\n";
            let mut hidden = false;
            let mut target_hidden = false;
            let mut count = 0;
            for l in output.lines() {
                if l.trim().starts_with("<PRIVATE") {
                    hidden = true;
                    continue;
                }
                if l.trim() == "PRIVATE>" {
                    hidden = false;
                    continue;
                }
                for (_, names, _, _) in words(l) {
                    if names.iter().any(|name| name == w) {
                        target_hidden = hidden
                    }
                    if !hidden {
                        count += 1
                    }
                }
            }
            return match fs::create_dir_all(dir).and_then(|_| fs::write(path, output)) {
                Ok(()) => format!(
                    "OK · define {w} · {} · {count} shareable{}",
                    if at.is_empty() {
                        "private +1"
                    } else {
                        "private updated"
                    },
                    if target_hidden {
                        String::new()
                    } else {
                        format!("\n⏎ pr {w}")
                    }
                ),
                Err(e) => format!("FAIL · define {w} · {e}"),
            };
        }
    }
    let (w, arg) = line.split_once(char::is_whitespace).unwrap_or((line, ""));
    let arg = arg.trim();
    if let Some(r) = w.strip_prefix("a:") {
        return crate::stack::dispatch("a", format!("{r} {arg}").trim());
    }
    if matches!(w, "a" | "d" | "UNDO" | "UNDO?") {
        return crate::stack::dispatch(w, arg);
    }
    crate::stack::break_undo();
    if let Some(r) = w.strip_prefix("def:") {
        return define(format!("{r} {arg}").trim());
    }
    if w == "aum" || w == "AUM" {
        return dispatch_with(if arg.is_empty() { "SKILL" } else { arg }, local);
    }
    if w.starts_with('#')
        || matches!(
            w,
            "tasks" | "TASKS" | "TOP" | "t" | "T" | "NEXT" | "next" | "n"
        )
        || (matches!(w, "show" | "SHOW") && arg.starts_with('#'))
    {
        return tasks_view(line, !local);
    }
    match w {
        "version" | "VERSION" => format!("OK · {w} · {VERSION}"),
        "summary" | "SUMMARY" => summary(arg),
        "Summary" => {
            "FAIL · Summary: not found · did you mean summary or SUMMARY? (case is exact)".into()
        }
        "summary?" => {
            "OK · summary? · dry run · would run: aum summary (reads aum-data/) · class: none"
                .into()
        }
        "status" | "STATUS" | "s" => status(w, arg),
        "HUD" | "hud" => match arg {
            "" => hud(),
            "on" | "off" => {
                format!("PARTIAL · HUD {arg} · only inside the REPL (the one-shot HUD is one line)")
            }
            _ => format!("FAIL · HUD {arg} · HUD [on|off]"),
        },
        "SKILL" | "skill" => skill(),
        "def" | "DEF" => define(arg),
        "HELP" | "help" => help(arg),
        "MORE" | "more" => {
            let data = fs::read_to_string(more_path()).unwrap_or_default();
            let _ = fs::remove_file(more_path());
            if data.is_empty() {
                "PARTIAL · MORE\nnothing more".into()
            } else {
                normal_page("OK · MORE", &data)
            }
        }
        "." | ".." | "..." => format!("PARTIAL · {w} · nothing to approve"),
        ")))" | "q" | "Q" => "OK · ))) · bye".into(),
        "C" => "OK · C · output window (0)\n(nothing ran)\nclosed".into(),
        "A/U" => "OK · register A/U (HUD)".into(),
        "alias" | "unalias" => shell::alias_command(w, arg),
        "/t" => crate::agent::directive(arg),
        "RESTART" if !local => crate::agent::dispatch(line),
        "forest" => forest(arg),
        "ui" | "pr" | "DERIVE?" | "ADOPT" => {
            format!("FAIL · {w} · not yet ported")
        }
        _ => {
            if let Some(out) = crate::commands::dispatch(w, arg) {
                return out;
            }
            if let Some((a, b)) = w.split_once('-') {
                if !a.is_empty()
                    && a.chars().all(|c| c.is_ascii_uppercase())
                    && b.chars().all(|c| c.is_ascii_digit())
                    && !b.is_empty()
                {
                    return format!("PARTIAL · ticket {w} · ask the tracker (agent: use your issue-tracker tool, e.g. Jira/Linear/GitHub Issues)");
                }
            }
            if local {
                return String::new();
            }
            fallback(w, arg, line)
        }
    }
}

fn fallback(w: &str, arg: &str, line: &str) -> String {
    let vocab = [
        "summary", "def", "status", "version", "tasks", "help", "HUD", "MORE", "NEXT", "TOP",
    ];
    if let Some(n) = vocab
        .iter()
        .max_by(|a, b| shell::similarity(w, a).total_cmp(&shell::similarity(w, b)))
        .filter(|n| shell::similarity(w, n) >= 0.7)
    {
        return format!("FAIL · {w}: not found · did you mean {n}?");
    }
    if !arg.is_empty() {
        return crate::agent::dispatch(line);
    }
    let u = w.to_uppercase();
    format!("FAIL · {u}\n{u}: not found · HELP · MORE lists commands")
}
pub(crate) fn json_string(s: &str) -> String {
    let mut out = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c.is_control() => out += &format!("\\u{:04x}", c as u32),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}
fn result_code(s: &str) -> i32 {
    if s.starts_with("FAIL") {
        2
    } else if s.starts_with("PARTIAL") {
        1
    } else {
        0
    }
}
fn log(line: &str, result: &str) {
    if let Ok(mut f) = fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(shell::history())
    {
        let _ = writeln!(
            f,
            "{} {:7} aum {line}",
            date("+%Y-%m-%d %H:%M:%S"),
            ["OK", "PARTIAL", "FAIL"][result_code(result) as usize]
        );
    }
}
pub fn run(args: &[String]) -> i32 {
    if let Some(code) = crate::workspace::run(args) {
        return code;
    }
    if args.is_empty() {
        return repl(false);
    }
    if args[0] == "--sh" {
        return shell::repl();
    }
    if args[0] == "--version" {
        println!("{VERSION}");
        return 0;
    }
    if matches!(args[0].as_str(), "--help" | "-h") {
        print!("{}", include_str!("aum-help.txt"));
        return 0;
    }
    if args[0].eq_ignore_ascii_case("am") {
        return crate::am_cli::run(&args[1..]);
    }
    let json = args[0] == "--json";
    let line = args[usize::from(json)..].join(" ");
    if !json && line.trim().is_empty() {
        return 0;
    }
    let result = dispatch(&line);
    let code = result_code(&result);
    log(&line, &result);
    if json {
        let suggestion = if result.contains(" · MORE)") {
            json_string("MORE")
        } else if let Some((_, s)) = result.rsplit_once("did you mean ") {
            json_string(s.trim_end_matches('?'))
        } else {
            "null".into()
        };
        println!(
            "{{\"code\":{},\"text\":{},\"suggestion\":{},\"project\":null}}",
            json_string(if result == "OK · ))) · bye" || result.starts_with("OK · C · output window") {
                "EXIT" // parity with aum.py: ))) and C end the session
            } else {
                ["OK", "PARTIAL", "FAIL"][code as usize]
            }),
            json_string(&result),
            suggestion
        );
        0
    } else {
        println!("{result}");
        code
    }
}
pub fn repl(dense: bool) -> i32 {
    use crate::line_edit::{Editor, Mode, ReadLine};
    let mut editor = Editor::new(if dense { Mode::Am } else { Mode::Aum });
    println!("{}", hud());
    loop {
        let l = match editor.read() {
            ReadLine::Line(l) => l,
            ReadLine::Interrupted => continue,
            ReadLine::Eof => return 0,
        };
        let s = l.trim();
        if s.is_empty() {
            continue;
        }
        if s == "q" || s == ")))" {
            return 0;
        }
        editor.remember(s);
        if dense {
            if let Some(plain) = s.strip_prefix('\\') {
                println!("{}", dispatch(plain));
                continue;
            }
            let line = format!(";{s}");
            let expanded = match am::expand(&line) {
                Ok(x) => x,
                Err(e) => {
                    println!("FAIL · am · {e}");
                    continue;
                }
            };
            println!("→ {expanded}");
            if let Ok(ins) = am::parse(&line) {
                for i in ins {
                    if matches!(
                        i.command.as_str(),
                        "STATUS" | "TOP" | "NEXT" | "MORE" | "DF" | "PS" | "DIFF"
                    ) {
                        println!("{}", dispatch(&i.command));
                        continue;
                    }
                    match shell::translate(&i.command) {
                        Ok(t) if !t.gated => println!("{}", shell::execute(&t)),
                        Ok(t) => println!("{}", t.show()),
                        Err(_) => println!("{}", dispatch(&i.command)),
                    }
                }
            }
        } else {
            println!("{}", dispatch(s))
        }
    }
}

/// Case-exact completion over commands and vocabulary, with def: prefix.
pub fn completions(before: &str) -> (usize, Vec<String>) {
    let start = before.rfind(char::is_whitespace).map_or(0, |i| i + 1);
    let prefix = &before[start..];
    let head = &before[..start];
    let commands = [
        "version", "VERSION", "summary", "SUMMARY", "status", "STATUS", "s", "def", "DEF", "HUD",
        "hud", "SKILL", "skill", "HELP", "help", "MORE", "more", "TOP", "t", "NEXT", "n", "tasks",
        "TASKS", "show", "SHOW", "LS", "RG", "TIME", "DIFF", "TAG", "PS", "DF", "WC", "LOG", "DAY",
        "SPEC", "HISTORY", "UNDO", "EL", "pr", "forest", "ui", "alias", "unalias", "propose",
        "accept", "reject", "RESTART", "DERIVE?", "ADOPT", "C", ")))", "q", "am", "cd", "pwd",
    ];
    let terms = || {
        let mut pool = std::collections::BTreeSet::<String>::new();
        for (_, names, _, _) in words(&read("words.md")) {
            pool.extend(names);
        }
        for (_, names, _, _) in words(&fs::read_to_string(private_path()).unwrap_or_default()) {
            pool.extend(names);
        }
        let (_, d) = dict();
        for r in dict_rows(&d) {
            pool.insert(r[1].into());
        }
        pool
    };
    if head.trim().is_empty() {
        if let Some((def, p)) = prefix.split_once(':') {
            if matches!(def, "def" | "DEF") {
                return (
                    start,
                    terms()
                        .into_iter()
                        .filter(|w| w.starts_with(p) && !w.contains(char::is_whitespace))
                        .map(|w| format!("{def}:{w}"))
                        .collect(),
                );
            }
        }
    }
    let mut pool: std::collections::BTreeSet<String> =
        commands.iter().map(|w| w.to_string()).collect();
    if !head.trim().is_empty() {
        pool.extend(terms());
    }
    (
        start,
        pool.into_iter()
            .filter(|w| w.starts_with(prefix) && !w.contains(char::is_whitespace))
            .collect(),
    )
}

fn forest(arg: &str) -> String {
    let mut brief = false;
    let mut svg = None;
    let mut words = Vec::new();
    let mut args = arg.split_whitespace();
    while let Some(w) = args.next() {
        match w {
            "--brief" => brief = true,
            "--svg" => {
                svg = args.next();
                if svg.is_none() {
                    return "FAIL · forest · --svg needs a file".into();
                }
            }
            _ => words.push(w),
        }
    }
    if words.is_empty() {
        return "FAIL · forest · needs a line: forest WORDS [--svg FILE]".into();
    }
    let line = words.join(" ");
    let mut trees = Vec::new();
    for word in &words {
        let mut branches = Vec::<(&str, String, String)>::new();
        if let Some(alias) = shell::alias_expansion(word) {
            branches.push(("alias", "alias table".into(), format!("{word} → {alias}")))
        }
        if crate::commands::NAMES.contains(word)
            || matches!(*word, "forest" | "ui" | "pr" | "RESTART")
        {
            branches.push(("command", "native command".into(), word.to_string()));
        }
        let (mut hits, _, cases) = definition_hits(word);
        hits.sort_by_key(|h| h.0);
        for (_, src, text) in hits {
            branches.push((
                "tier",
                src,
                text.split_whitespace().collect::<Vec<_>>().join(" "),
            ))
        }
        for c in cases {
            branches.push((
                "case",
                "case form".into(),
                format!("{c} (a different word: case carries meaning)"),
            ))
        }
        let (_, vocab) = completions("");
        let mut near: Vec<_> = vocab
            .into_iter()
            .filter(|w| w != word && shell::similarity(word, w) >= 0.75)
            .collect();
        near.sort_by(|a, b| {
            shell::similarity(word, b)
                .total_cmp(&shell::similarity(word, a))
                .then(b.cmp(a))
        });
        for n in near.into_iter().take(3) {
            branches.push((
                "typo",
                "vocabulary neighbour".into(),
                format!("{word} ≈ {n}"),
            ))
        }
        if branches.is_empty() {
            branches.push((
                "void",
                "no rule holds".into(),
                "void-function (judge / LLM call site)".into(),
            ))
        }
        trees.push((word, branches));
    }
    let count = trees.iter().map(|(_, b)| b.len()).sum::<usize>();
    let void = trees.iter().filter(|(_, b)| b[0].0 == "void").count();
    let mut out = format!(
        "OK · forest · {} word{} · {count} branches · {void} void",
        words.len(),
        if words.len() == 1 { "" } else { "s" }
    );
    if let Some(path) = svg {
        let esc = |s: &str| {
            s.replace('&', "&amp;")
                .replace('<', "&lt;")
                .replace('>', "&gt;")
                .replace('"', "&quot;")
        };
        let height = count * 22 + 40;
        let mut doc=format!("<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 1100 {height}\" width=\"1100\" height=\"{height}\" font-family=\"monospace\" font-size=\"12\"><text x=\"8\" y=\"20\">{}</text>",esc(&line));
        let mut y = 40;
        for (word, bs) in &trees {
            let mid = y + (bs.len() - 1) * 11;
            doc+=&format!("<path d=\"M100 20 L200 {mid}\" stroke=\"#888\" fill=\"none\"/><text x=\"205\" y=\"{mid}\">{}</text>",esc(word));
            for (kind, src, text) in bs {
                doc+=&format!("<path d=\"M275 {mid} L330 {y}\" stroke=\"#bbb\" fill=\"none\"/><text x=\"335\" y=\"{y}\">{}</text>",esc(&cut(&format!("{kind} · {src}: {text}"),110)));
                y += 22
            }
        }
        doc += "</svg>\n";
        if let Err(e) = fs::write(path, doc) {
            return format!("FAIL · forest · {e}");
        }
        out += &format!(" · svg {path}");
    }
    if !brief {
        out += &format!(
            "\n#+TITLE: forest · {line}\n#+PROPERTY: words {} · branches {count}",
            words.len()
        )
    }
    for (word, bs) in trees {
        let kinds = ["step0", "alias", "command", "tier", "case", "typo", "void"];
        let counts: Vec<_> = kinds
            .iter()
            .map(|k| (*k, bs.iter().filter(|b| b.0 == *k).count()))
            .filter(|(_, n)| *n > 0)
            .collect();
        if brief {
            out += &format!(
                "\n{word:<10} {:>2} · {}",
                bs.len(),
                counts
                    .iter()
                    .map(|(k, n)| if *n == 1 {
                        k.to_string()
                    } else {
                        format!("{k}×{n}")
                    })
                    .collect::<Vec<_>>()
                    .join(" ")
            )
        } else {
            out += &format!(
                "\n* {word}\n:PROPERTIES:\n:BRANCHES: {}\n:KINDS: {}\n:END:",
                bs.len(),
                counts.iter().map(|(k, _)| *k).collect::<Vec<_>>().join(" ")
            );
            for (kind, src, text) in bs {
                out += &format!("\n** {kind} · {src}\n   {text}")
            }
        }
    }
    out
}
