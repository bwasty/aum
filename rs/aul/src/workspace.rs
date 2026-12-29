//! Native workspace discovery and scoped read-only commands.
use crate::{
    board, core,
    line_edit::{Editor, Mode, ReadLine},
    shell,
};
use std::{
    env, fs,
    path::{Path, PathBuf},
    process::Command,
};

#[derive(Clone, Debug)]
struct Project {
    name: String,
    root: PathBuf,
}
#[derive(Clone, Debug)]
struct Workspace {
    name: String,
    roots: Vec<String>,
    projects: Vec<Project>,
    tracker: Option<String>,
}
fn expand_home(s: &str) -> PathBuf {
    if s == "~" {
        shell::home()
    } else if let Some(s) = s.strip_prefix("~/") {
        shell::home().join(s)
    } else {
        PathBuf::from(s)
    }
}
fn board_path(p: &Path) -> Option<PathBuf> {
    let exact = p.join("TASKS.md");
    if exact.is_file() {
        return Some(exact);
    }
    let hits: Vec<_> = fs::read_dir(p)
        .ok()?
        .flatten()
        .map(|e| e.path())
        .filter(|p| {
            p.is_file()
                && p.file_name()
                    .is_some_and(|n| n.to_string_lossy().eq_ignore_ascii_case("TASKS.md"))
        })
        .collect();
    if hits.len() == 1 {
        hits.into_iter().next()
    } else {
        None
    }
}
fn basename(p: &Path) -> String {
    p.file_name()
        .map(|n| n.to_string_lossy().into())
        .unwrap_or_else(|| p.display().to_string())
}
fn expand(root: &Path, star: bool) -> Vec<PathBuf> {
    let Ok(root) = root.canonicalize() else {
        return Vec::new();
    };
    if !root.is_dir() {
        return Vec::new();
    }
    let mut children: Vec<_> = fs::read_dir(&root)
        .ok()
        .into_iter()
        .flatten()
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.is_dir() && !basename(p).starts_with('.') && p.join(".git").exists())
        .collect();
    children.sort_by_key(|p| basename(p).to_lowercase());
    if star || (!root.join(".git").exists() && board_path(&root).is_none() && !children.is_empty())
    {
        children
    } else {
        vec![root]
    }
}
fn load() -> Vec<Workspace> {
    let path = core::private_home().join("workspaces.md");
    let text = fs::read_to_string(&path).unwrap_or_default();
    let base = path.parent().unwrap_or(Path::new("."));
    text.lines()
        .filter_map(|line| {
            let (name, rest) = line
                .trim()
                .strip_prefix("- **")
                .or_else(|| line.trim().strip_prefix("* **"))?
                .split_once("**")?;
            let mut parts = rest.trim_start_matches(':').trim().split(" · ");
            let roots = parts.next()?;
            let tracker = parts.find_map(|s| s.strip_prefix("board:").map(|s| s.trim().into()));
            let mut ws = Workspace {
                name: name.trim().into(),
                roots: Vec::new(),
                projects: Vec::new(),
                tracker,
            };
            for r in roots.split(',') {
                let raw = r.trim().trim_matches('`');
                let (label, p) = raw
                    .split_once('=')
                    .filter(|(l, _)| {
                        l.chars()
                            .all(|c| c.is_ascii_alphanumeric() || "_.-".contains(c))
                    })
                    .map(|(l, p)| (Some(l), p))
                    .unwrap_or((None, raw));
                let star = p.ends_with("/*");
                let mut path = expand_home(if star { &p[..p.len() - 2] } else { p });
                if path.is_relative() {
                    path = base.join(path)
                }
                ws.roots.push(format!(
                    "{}{}",
                    path.display(),
                    if star { "/*" } else { "" }
                ));
                for root in expand(&path, star) {
                    if !ws.projects.iter().any(|p| p.root == root) {
                        ws.projects.push(Project {
                            name: label.map(str::to_string).unwrap_or_else(|| basename(&root)),
                            root,
                        })
                    }
                }
            }
            Some(ws)
        })
        .collect()
}
fn select(name: &str) -> Option<Workspace> {
    if let Some(w) = load()
        .into_iter()
        .find(|w| w.name.eq_ignore_ascii_case(name))
    {
        return Some(w);
    }
    let p = expand_home(name);
    if p.is_dir() {
        let projects = expand(&p, false)
            .into_iter()
            .map(|root| Project {
                name: basename(&root),
                root,
            })
            .collect();
        Some(Workspace {
            name: basename(&p),
            roots: vec![p.display().to_string()],
            projects,
            tracker: None,
        })
    } else {
        None
    }
}
fn listing(current: Option<&Workspace>) -> String {
    let all = load();
    let path = board::shown(&core::private_home().join("workspaces.md"));
    if all.is_empty() {
        return format!(
            "PARTIAL · ws · no {path}\nformat: - **NAME**: PATH[, PATH…][ · board: jira KEY …]"
        );
    }
    let mut out = format!("OK · ws · {} workspaces · {path}", all.len());
    for w in all {
        out += &format!(
            "\n{} {} · {} projects{}",
            if current.is_some_and(|c| c.name == w.name) {
                "*"
            } else {
                " "
            },
            w.name,
            w.projects.len(),
            w.tracker
                .map(|t| format!(" · board: {}", t.split_whitespace().next().unwrap_or("")))
                .unwrap_or_default()
        )
    }
    out
}
fn find(w: &Workspace, name: &str) -> Result<usize, String> {
    for mode in 0..4 {
        let hits: Vec<_> = w
            .projects
            .iter()
            .enumerate()
            .filter(|(_, p)| match mode {
                0 => p.name == name,
                1 => p.name.eq_ignore_ascii_case(name),
                2 => p.name.starts_with(name),
                _ => p.name.to_lowercase().starts_with(&name.to_lowercase()),
            })
            .collect();
        if hits.len() == 1 {
            return Ok(hits[0].0);
        }
        if hits.len() > 1 {
            return Err(format!(
                "ambiguous: {}",
                hits.iter()
                    .map(|(_, p)| p.name.as_str())
                    .collect::<Vec<_>>()
                    .join(", ")
            ));
        }
    }
    Err("no such project (LS at ~ lists them)".into())
}
fn items(p: &Project) -> Option<(PathBuf, String, Vec<board::Ticket>)> {
    let path = board_path(&p.root)?;
    let text = fs::read_to_string(&path).ok()?;
    let mut tickets = board::parse(&text);
    if tickets.is_empty() {
        for (i, l) in text.lines().enumerate() {
            if let Some(item) = l.trim_start().strip_prefix("- [") {
                let Some((status, title)) = item.split_once("] ") else {
                    continue;
                };
                if !matches!(status, " " | "x" | "X") {
                    continue;
                }
                tickets.push(board::Ticket {
                    id: (tickets.len() + 1).to_string(),
                    title: title.into(),
                    state: String::new(),
                    start: i,
                    end: i + 1,
                    tier: 4,
                    top: false,
                    closed: status != " ",
                    level: 1,
                })
            }
        }
    }
    Some((path, text, tickets))
}
fn open(t: &[board::Ticket]) -> Vec<&board::Ticket> {
    let mut a = board::top(t);
    a.extend(t.iter().filter(|t| !t.closed && !t.top && t.tier != 3));
    a
}
fn counts(t: &[board::Ticket]) -> String {
    let done = t.iter().filter(|t| t.closed).count();
    let blocked = t.iter().filter(|t| !t.closed && t.tier == 3).count();
    format!(
        "{} open/{done} done{}",
        t.len() - done - blocked,
        if blocked > 0 {
            format!(" · {blocked} blocked")
        } else {
            String::new()
        }
    )
}
struct Session {
    ws: Workspace,
    project: Option<usize>,
    previous: Option<Option<usize>>,
    interactive: bool,
}
impl Session {
    fn here(&self) -> String {
        self.project
            .map(|i| format!("~/{}", self.ws.projects[i].name))
            .unwrap_or("~".into())
    }
    fn board(&self, w: &str) -> String {
        if let Some(i) = self.project {
            let p = &self.ws.projects[i];
            let here = self.here();
            let Some((path, text, t)) = items(p) else {
                return format!("PARTIAL · {w} · {here} · no TASKS.md here");
            };
            if w == "TASKS" {
                return core::normal_page(
                    &format!(
                        "OK · TASKS · {here}/{} · {} lines · {}",
                        basename(&path),
                        text.lines().count(),
                        counts(&t)
                    ),
                    text.trim_end(),
                );
            }
            let a = open(&t);
            let Some(first) = a.first() else {
                return format!("OK · {w} · {here}\nnothing open");
            };
            let row = |t: &board::Ticket| {
                if w == "TOP" {
                    format!("#{} {}", t.id, t.title)
                } else {
                    format!("#{} · next · {}", t.id, t.title)
                }
            };
            let mut out = format!("OK · {w} · {here}\n{}", row(first));
            if w == "NEXT" {
                out += "\n⏎ ."
            }
            if a.len() > 1 {
                let mut p = shell::history().into_os_string();
                p.push(".more");
                let _ = fs::write(
                    PathBuf::from(p),
                    a[1..].iter().map(|t| row(t)).collect::<Vec<_>>().join("\n") + "\n",
                );
                out += &format!("\n… (+{} lines · MORE)", a.len() - 1)
            }
            return out;
        }
        let mut rows = Vec::new();
        for p in &self.ws.projects {
            if let Some((_, _, t)) = items(p) {
                let a = open(&t);
                if w == "NEXT" {
                    if let Some(top) = a.first() {
                        return format!(
                            "OK · NEXT · {} · #{} {}\n⏎ cd {}",
                            p.name, top.id, top.title, p.name
                        );
                    }
                } else if w == "TOP" {
                    rows.push(format!(
                        "{} · {}",
                        p.name,
                        a.first()
                            .map(|t| format!("#{} {}", t.id, t.title))
                            .unwrap_or("nothing open".into())
                    ))
                } else {
                    rows.push(format!("{} · {}", p.name, counts(&t)))
                }
            } else if w != "NEXT" {
                rows.push(format!(
                    "{} · {}",
                    p.name,
                    if self.ws.tracker.is_some() {
                        "via tracker"
                    } else {
                        "—"
                    }
                ))
            }
        }
        if w == "NEXT" {
            return format!(
                "PARTIAL · NEXT · ~ · nothing open in {} projects",
                self.ws.projects.len()
            );
        }
        if let Some(tr) = &self.ws.tracker {
            rows.push(format!(
                "via tracker ({tr}): ask the tracker (agent: use your issue-tracker tool)"
            ))
        }
        format!(
            "OK · {w} · ~ · {} · {} projects\n{}",
            self.ws.name,
            self.ws.projects.len(),
            rows.join("\n")
        )
    }
    fn dispatch(&mut self, line: &str) -> String {
        let (w, arg) = line.split_once(' ').unwrap_or((line, ""));
        let arg = arg.trim();
        if w == "ws" {
            if arg.is_empty() {
                return listing(Some(&self.ws));
            }
            if let Some(ws) = select(arg) {
                self.ws = ws;
                self.project = None;
                self.previous = None;
                return format!(
                    "OK · ws {} · {} projects · cd ~\n{}",
                    self.ws.name,
                    self.ws.projects.len(),
                    self.ws
                        .projects
                        .iter()
                        .map(|p| format!("{}/", p.name))
                        .collect::<Vec<_>>()
                        .join("\n")
                );
            }
            return format!("FAIL · ws {arg} · no workspace {arg}");
        }
        if w == "cd" {
            let dest = match arg {
                "" | "~" => None,
                ".." if self.project.is_none() => {
                    return "FAIL · cd .. · outside the workspace (~ is its root)".into()
                }
                ".." => None,
                "-" => match self.previous {
                    Some(p) => p,
                    None => return "FAIL · cd - · no previous directory".into(),
                },
                _ => {
                    let name = arg.strip_prefix("~/").unwrap_or(arg).trim_end_matches('/');
                    if name.contains('/') || name.starts_with('.') || name.is_empty() {
                        return format!("FAIL · cd {arg} · outside the workspace");
                    }
                    match find(&self.ws, name) {
                        Ok(i) => Some(i),
                        Err(e) => return format!("FAIL · cd {arg} · {e}"),
                    }
                }
            };
            self.previous = Some(self.project);
            self.project = dest;
            let suffix = match self.project {
                None => format!(" · {} · {} projects", self.ws.name, self.ws.projects.len()),
                Some(i) if !self.interactive => format!(
                    "\n(one-shot: --project {} keeps it)",
                    self.ws.projects[i].name
                ),
                Some(_) => String::new(),
            };
            return format!("OK · cd {}{suffix}\n⏎ TOP", self.here());
        }
        if matches!(w, "pwd" | "PWD") {
            return if let Some(i) = self.project {
                format!(
                    "OK · pwd · {}\n{}",
                    self.here(),
                    self.ws.projects[i].root.display()
                )
            } else {
                format!(
                    "OK · pwd · ~ · {} · {} projects\n{}",
                    self.ws.name,
                    self.ws.projects.len(),
                    self.ws.roots.join("\n")
                )
            };
        }
        if arg.is_empty() {
            let board = match w {
                "t" | "T" | "TOP" => Some("TOP"),
                "n" | "next" | "NEXT" => Some("NEXT"),
                "TASKS" | "tasks" => Some("TASKS"),
                _ => None,
            };
            if let Some(w) = board {
                return self.board(w);
            }
        }
        if self.project.is_none() {
            if matches!(w, "LS" | "ls") {
                return format!(
                    "OK · LS · ~ · {} projects\n{}",
                    self.ws.projects.len(),
                    self.ws
                        .projects
                        .iter()
                        .map(|p| format!("{}/", p.name))
                        .collect::<Vec<_>>()
                        .join("\n")
                );
            }
            if matches!(w, "s" | "status" | "STATUS") {
                let mut rows = Vec::new();
                let mut dirty = 0;
                for p in &self.ws.projects {
                    if !p.root.join(".git").exists() {
                        rows.push(format!("{} · no git", p.name));
                        continue;
                    }
                    let r = Command::new("git")
                        .args(["--no-optional-locks", "status", "--short", "--branch"])
                        .current_dir(&p.root)
                        .output();
                    if let Ok(r) = r {
                        let text = String::from_utf8_lossy(&r.stdout);
                        let mut l = text.lines();
                        let first = l.next().unwrap_or("## ?").trim_start_matches("## ");
                        let count = l.count();
                        dirty += usize::from(count > 0);
                        rows.push(format!(
                            "{} · {first} · {}",
                            p.name,
                            if count > 0 {
                                format!("{count} changed")
                            } else {
                                "clean".into()
                            }
                        ))
                    } else {
                        rows.push(format!("{} · git failed", p.name))
                    }
                }
                return format!(
                    "OK · STATUS · ~ · {} projects · {dirty} dirty\n{}",
                    self.ws.projects.len(),
                    rows.join("\n")
                );
            }
            if matches!(
                w,
                "cat"
                    | "head"
                    | "tail"
                    | "RG"
                    | "rg"
                    | "SHOW"
                    | "show"
                    | "DIFF"
                    | "diff"
                    | "git"
                    | "find"
                    | "du"
            ) {
                return format!(
                    "PARTIAL · {w} · at ~ (workspace {}): cd NAME first",
                    self.ws.name
                );
            }
            return core::dispatch(line);
        }
        let p = &self.ws.projects[self.project.unwrap()];
        // Scope only known read-only filesystem words. Do not change the process
        // cwd for model or arbitrary command dispatch.
        if matches!(
            w,
            "LS" | "ls"
                | "RG"
                | "rg"
                | "SHOW"
                | "show"
                | "DIFF"
                | "diff"
                | "status"
                | "STATUS"
                | "s"
                | "git"
                | "cat"
                | "head"
                | "tail"
                | "find"
                | "du"
                | "TAG"
                | "tag"
        ) {
            if matches!(w, "cat" | "head" | "tail" | "LS" | "ls" | "du") {
                for a in arg.split_whitespace() {
                    if a.starts_with(['-', '+']) || a.parse::<usize>().is_ok() {
                        continue;
                    }
                    let path = Path::new(a);
                    if path.is_absolute()
                        || path
                            .components()
                            .any(|c| matches!(c, std::path::Component::ParentDir))
                        || p.root
                            .join(a)
                            .canonicalize()
                            .is_ok_and(|x| !x.starts_with(&p.root))
                    {
                        return format!("FAIL · {w} {a} · outside the project ({})", self.here());
                    }
                }
            }
            let old = env::current_dir().unwrap_or_default();
            let old_root = env::var_os("AUM_ROOT");
            if env::set_current_dir(&p.root).is_err() {
                return format!("FAIL · {w} · cannot enter project");
            }
            env::set_var("AUM_ROOT", &p.root);
            let result = core::dispatch(line);
            let _ = env::set_current_dir(old);
            if let Some(r) = old_root {
                env::set_var("AUM_ROOT", r)
            } else {
                env::remove_var("AUM_ROOT")
            }
            return result;
        }
        core::dispatch(line)
    }
}
pub fn run(args: &[String]) -> Option<i32> {
    let mut ws = env::var("AUM_WS").ok();
    let mut project = env::var("AUM_PROJECT").ok();
    let mut json = false;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--json" => {
                json = true;
                i += 1
            }
            "--ws" | "--project" => {
                if i + 1 == args.len() {
                    println!("FAIL · {} · needs a name", args[i]);
                    return Some(2);
                }
                if args[i] == "--ws" {
                    ws = Some(args[i + 1].clone())
                } else {
                    project = Some(args[i + 1].clone())
                }
                i += 2
            }
            _ => break,
        }
    }
    if ws.is_none() && args.get(i).is_some_and(|s| s == "ws") {
        if let Some(name) = args.get(i + 1) {
            if let Some(selected) = select(name) {
                println!(
                    "OK · ws {} · {} projects · cd ~\n{}",
                    selected.name,
                    selected.projects.len(),
                    selected
                        .projects
                        .iter()
                        .map(|p| format!("{}/", p.name))
                        .collect::<Vec<_>>()
                        .join("\n")
                );
                return Some(0);
            } else {
                println!("FAIL · ws {name} · no workspace {name}");
                return Some(2);
            }
        } else {
            println!("{}", listing(None));
            return Some(if load().is_empty() { 1 } else { 0 });
        }
    }
    let Some(name) = ws else {
        if project.is_some() {
            println!("FAIL · --project · needs a workspace");
            return Some(2);
        }
        return None;
    };
    let Some(ws) = select(&name) else {
        println!("FAIL · ws {name} · no workspace {name}");
        return Some(2);
    };
    let chosen = match project {
        Some(p) => match find(&ws, &p) {
            Ok(i) => Some(i),
            Err(e) => {
                println!("FAIL · --project {p} · {e}");
                return Some(2);
            }
        },
        None => None,
    };
    let mut session = Session {
        ws,
        project: chosen,
        previous: None,
        interactive: i == args.len(),
    };
    if i == args.len() {
        let mut ed = Editor::new(Mode::Aum);
        println!("{}", session.dispatch("pwd"));
        loop {
            match ed.read() {
                ReadLine::Line(l) if l.trim() == "q" => return Some(0),
                ReadLine::Line(l) => {
                    if !l.trim().is_empty() {
                        ed.remember(l.trim());
                        println!("{}", session.dispatch(l.trim()))
                    }
                }
                ReadLine::Interrupted => continue,
                ReadLine::Eof => return Some(0),
            }
        }
    }
    let text = session.dispatch(&args[i..].join(" "));
    let code = if text.starts_with("FAIL") {
        2
    } else if text.starts_with("PARTIAL") {
        1
    } else {
        0
    };
    if json {
        let q = core::json_string;
        let suggestion = text
            .lines()
            .find_map(|s| s.strip_prefix("⏎ "))
            .map(q)
            .unwrap_or("null".into());
        let project = session
            .project
            .map(|i| q(&session.ws.projects[i].name))
            .unwrap_or("null".into());
        println!(
            "{{\"code\":{},\"text\":{},\"suggestion\":{suggestion},\"project\":{project}}}",
            q(["OK", "PARTIAL", "FAIL"][code]),
            q(&text)
        );
        Some(0)
    } else {
        println!("{text}");
        Some(code as i32)
    }
}
