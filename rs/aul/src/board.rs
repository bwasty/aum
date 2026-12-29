use crate::core::{private_home, root};
use std::{
    env, fs,
    path::{Path, PathBuf},
};
pub fn board() -> Option<(PathBuf, &'static str)> {
    if let Some(p) = env::var_os("AUM_TASKS") {
        return Some((p.into(), "$AUM_TASKS"));
    }
    for (p, src) in [
        (private_home().join("TASKS.md"), "private"),
        (PathBuf::from("TASKS.md"), "repo"),
        (root().join("TASKS.md"), "data"),
    ] {
        if p.is_file() {
            return Some((p.canonicalize().unwrap_or(p), src));
        }
    }
    None
}
pub fn shown(p: &Path) -> String {
    let h = crate::shell::home();
    p.strip_prefix(&h)
        .map(|p| format!("~/{}", p.display()))
        .unwrap_or_else(|_| p.display().to_string())
}
#[derive(Clone, Debug)]
pub struct Ticket {
    pub id: String,
    pub title: String,
    pub state: String,
    pub start: usize,
    pub end: usize,
    pub tier: usize,
    pub top: bool,
    pub closed: bool,
    pub level: usize,
}
impl Ticket {
    pub fn num(&self) -> u64 {
        self.id
            .chars()
            .take_while(|c| c.is_ascii_digit())
            .collect::<String>()
            .parse()
            .unwrap_or(0)
    }
}
pub const TIERS: [&str; 6] = ["DOING", "TOP", "NEXT", "WAITING", "NEW", "LATER"];
fn heading(l: &str) -> Option<(usize, &str)> {
    let k = l.chars().take_while(|c| *c == '#').count();
    if k == 0 || k > 6 {
        return None;
    }
    let rest = &l[k..];
    if !rest.starts_with(' ') && k != 1 {
        return None;
    }
    Some((k, rest.trim_start()))
}
fn ticket_head(l: &str) -> Option<(usize, &str, &str)> {
    let (level, rest) = heading(l)?;
    let rest = if level > 1 {
        rest.strip_prefix('#')?
    } else {
        rest
    };
    let (id, tail) = rest.split_once(char::is_whitespace)?;
    if !id.starts_with(|c: char| c.is_ascii_digit())
        || !id.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
    {
        return None;
    }
    Some((level, id, tail.trim()))
}
fn closed(s: &str, state: &str) -> bool {
    const C: &[&str] = &[
        "DONE",
        "CLOSED",
        "REJECTED",
        "MOVED",
        "DROPPED",
        "WONTFIX",
        "CANCELED",
        "CANCELLED",
    ];
    let tokens = |s: &str| {
        s.split(|c: char| !c.is_alphabetic())
            .map(str::to_uppercase)
            .collect::<Vec<_>>()
    };
    s.contains('✅')
        || C.iter().any(|w| s.starts_with(w))
        || s.split(['[', '('])
            .skip(1)
            .filter_map(|x| x.split([']', ')']).next())
            .any(|x| {
                C.iter().any(|w| {
                    x.trim_start().to_uppercase().starts_with(w)
                        || x.split(|c: char| !c.is_alphabetic()).any(|t| t == *w)
                })
            })
        || tokens(state.split('.').next().unwrap_or(""))
            .iter()
            .any(|w| C.contains(&w.as_str()))
}
pub fn parse(text: &str) -> Vec<Ticket> {
    let lines: Vec<_> = text.lines().collect();
    let mut fence = false;
    let mut result = Vec::<Ticket>::new();
    for (i, l) in lines.iter().enumerate() {
        if l.trim_start().starts_with("```") || l.trim_start().starts_with("~~~") {
            fence = !fence;
            continue;
        }
        if fence {
            continue;
        }
        let h = ticket_head(l);
        if let Some(t) = result.last_mut() {
            if t.end == lines.len()
                && (h.is_some() || heading(l).is_some_and(|(level, _)| level <= t.level))
            {
                t.end = i
            }
        }
        if let Some((level, id, rest)) = h {
            let tag = rest.strip_prefix('[').and_then(|x| x.split_once(']'));
            let state = tag.map(|(x, _)| x).unwrap_or("");
            let mut title = rest;
            while let Some((_, tail)) = title.strip_prefix('[').and_then(|x| x.split_once(']')) {
                title = tail.trim_start()
            }
            let mut detail = "";
            for line in &lines[i + 1..] {
                if heading(line).is_some() {
                    break;
                }
                let s = line
                    .trim()
                    .trim_start_matches(['-', '*', ' '])
                    .replace("**", "");
                if s.to_lowercase().starts_with("state:") || s.to_lowercase().starts_with("status:")
                {
                    detail = line
                        .split_once(':')
                        .map(|(_, x)| x.trim().trim_matches('*').trim())
                        .unwrap_or("");
                    break;
                }
            }
            let classifier = if tag.is_some() {
                state
            } else if !detail.is_empty() {
                detail
            } else {
                rest
            };
            let lower = classifier.to_lowercase();
            let sets = [
                &["in progress", "doing", "in development", "running", "wip"][..],
                &["top prio", "urgent", "due", "today"],
                &[
                    "next",
                    "ready",
                    "groomed",
                    "approved",
                    "authorized",
                    "authorised",
                    "open",
                ],
                &[
                    "waiting", "review", "blocked", "on hold", "queued", "staged", "demo",
                ],
                &[],
                &[
                    "backlog",
                    "maybe",
                    "idea",
                    "postponed",
                    "parked",
                    "tabled",
                    "off",
                    "later",
                    "dormant",
                    "someday",
                ],
            ];
            let lower = &lower;
            let mut tier = sets
                .iter()
                .enumerate()
                .flat_map(|(i, words)| {
                    words
                        .iter()
                        .filter_map(move |w| lower.find(w).map(|pos| (pos, i)))
                })
                .min()
                .map(|(_, i)| i)
                .unwrap_or(4);
            let top = rest.contains("TOP PRIO");
            if top && tier > 1 {
                tier = 1
            }
            result.push(Ticket {
                id: id.into(),
                title: title.into(),
                state: if state.is_empty() {
                    detail.into()
                } else {
                    state.into()
                },
                start: i,
                end: lines.len(),
                tier,
                top,
                closed: closed(rest, detail),
                level,
            });
        }
    }
    result
}
pub fn read() -> (Option<(PathBuf, &'static str)>, String, Vec<Ticket>) {
    let path = board();
    let text = path
        .as_ref()
        .and_then(|(p, _)| fs::read_to_string(p).ok())
        .unwrap_or_default();
    let tickets = parse(&text);
    (path, text, tickets)
}
pub fn ranked(t: &[Ticket]) -> Vec<&Ticket> {
    let mut a: Vec<_> = t.iter().filter(|t| !t.closed).collect();
    a.sort_by_key(|t| (t.tier, std::cmp::Reverse(t.num()), t.start));
    a
}
pub fn top(t: &[Ticket]) -> Vec<&Ticket> {
    let mut a: Vec<_> = t
        .iter()
        .filter(|t| !t.closed && t.top && t.tier != 3)
        .collect();
    a.sort_by_key(|t| (std::cmp::Reverse(t.tier == 0), std::cmp::Reverse(t.num())));
    a
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn mixed_board_and_fences() {
        let text="# 1 [DONE] Closed\n# 2 [IN PROGRESS] TOP PRIO Current\n```\n# 99 [open] fake\n```\n### #3 Waiting\n- State: waiting on review\n";
        let t = parse(text);
        assert_eq!(t.len(), 3);
        assert_eq!(
            ranked(&t).iter().map(|t| t.id.as_str()).collect::<Vec<_>>(),
            ["2", "3"]
        );
        assert_eq!(top(&t)[0].id, "2");
    }
}
