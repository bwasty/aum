//! Dense AU/M parsing. Positions count Unicode scalar values, not bytes.
#[derive(Clone, Copy, Debug)]
pub struct Primitive {
    pub key: char,
    pub monadic: Option<&'static str>,
    pub dyadic: Option<&'static str>,
    pub source: &'static str,
}

macro_rules! prim {
    ($key:literal, $m:expr, $d:expr, $src:literal) => {
        Primitive {
            key: $key,
            monadic: $m,
            dyadic: $d,
            source: $src,
        }
    };
}

pub const PRIMITIVES: &[Primitive] = &[
    prim!('.', Some("."), None, "grammar"),
    prim!(':', Some("::"), None, "grammar"),
    prim!('-', Some("d"), None, "grammar"),
    prim!('q', Some("q"), None, "grammar"),
    prim!('>', Some("MORE"), None, "chatsh"),
    prim!('*', Some("TOP"), None, "chatsh"),
    prim!('n', Some("NEXT"), None, "chatsh"),
    prim!('?', Some("HELP"), Some("def"), "chatsh+aum"),
    prim!('!', Some("SHOW"), Some("SHOW"), "chatsh"),
    prim!('+', None, Some("a:"), "chatsh"),
    prim!('l', Some("LS"), Some("LS"), "chatsh"),
    prim!('g', None, Some("RG"), "chatsh"),
    prim!('s', Some("STATUS"), None, "chatsh"),
    prim!('d', Some("DIFF"), Some("DIFF"), "chatsh"),
    prim!('#', Some("summary"), None, "aum"),
    prim!('@', Some("HUD"), Some("HUD"), "aum"),
    prim!('t', Some("TOP"), None, "chatsh"),
    prim!('p', Some("PS"), None, "chatsh"),
    prim!('f', Some("DF"), None, "chatsh"),
];

pub const MAX_FOLD_ITERATIONS: u8 = 20;
fn primitive(c: char) -> Option<&'static Primitive> {
    PRIMITIVES.iter().find(|p| p.key == c)
}
fn whitespace(c: char) -> bool {
    c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)
}
fn adverb(c: char) -> bool {
    matches!(c, '/' | '\\')
}
fn argument_end(chars: &[char], mut i: usize) -> usize {
    while i < chars.len() {
        let c = chars[i];
        if whitespace(c) || adverb(c) || (primitive(c).is_some() && !c.is_ascii_alphabetic()) {
            break;
        }
        i += 1;
    }
    i
}

pub fn is_am_line(line: &str) -> bool {
    let line = line.trim_start_matches(whitespace);
    line.starts_with(';') && !line.starts_with(";;")
}
pub fn unescape_literal(line: &str) -> &str {
    let trimmed = line.trim_start_matches(whitespace);
    if trimmed.starts_with(";;") {
        &trimmed[1..]
    } else {
        line
    }
}

fn split_line(line: &str) -> (&str, Option<&str>) {
    let line = line.trim_start_matches(whitespace);
    let code = line.strip_prefix(';').unwrap_or(line);
    if let Some((code, comment)) = code.split_once(" //") {
        let comment = comment.trim_matches(whitespace);
        (code, (!comment.is_empty()).then_some(comment))
    } else {
        (code, None)
    }
}

#[derive(Debug, PartialEq, Eq)]
enum Token {
    Prim(char),
    Adverb(char),
    Arg(String),
}
fn tokenize(code: &str) -> Vec<(usize, Token)> {
    let chars: Vec<char> = code.chars().collect();
    let mut tokens = Vec::new();
    let mut i = 0;
    let mut expect_arg = false;
    let mut last_prim = false;
    while i < chars.len() {
        let c = chars[i];
        if whitespace(c) {
            i += 1;
            last_prim = false;
            continue;
        }
        if adverb(c) && last_prim {
            tokens.push((i, Token::Adverb(c)));
            i += 1;
            last_prim = false;
            continue;
        }
        if c == '"' {
            let start = i;
            i += 1;
            let mut j = i;
            while j < chars.len() && chars[j] != '"' {
                j += if chars[j] == '\\' && j + 1 < chars.len() {
                    2
                } else {
                    1
                };
            }
            let arg: String = chars[i..j].iter().collect();
            tokens.push((
                start,
                Token::Arg(arg.replace("\\\"", "\"").replace("\\\\", "\\")),
            ));
            i = j + 1;
            expect_arg = false;
            last_prim = false;
            continue;
        }
        if expect_arg {
            let j = argument_end(&chars, i);
            if j > i {
                tokens.push((i, Token::Arg(chars[i..j].iter().collect())));
            }
            i = j;
            expect_arg = false;
            last_prim = false;
            continue;
        }
        if adverb(c) {
            tokens.push((i, Token::Adverb(c)));
            i += 1;
            last_prim = false;
            continue;
        }
        if let Some(p) = primitive(c) {
            tokens.push((i, Token::Prim(c)));
            i += 1;
            last_prim = true;
            if i < chars.len() && adverb(chars[i]) {
                continue;
            }
            if i < chars.len() && !whitespace(chars[i]) {
                if p.dyadic.is_some() {
                    let j = argument_end(&chars, i);
                    if j > i {
                        tokens.push((i, Token::Arg(chars[i..j].iter().collect())));
                        i = j;
                        last_prim = false;
                    }
                }
            } else if p.dyadic.is_some() {
                expect_arg = true;
            }
        } else {
            let j = argument_end(&chars, i);
            tokens.push((i, Token::Arg(chars[i..j].iter().collect())));
            i = j;
            expect_arg = false;
            last_prim = false;
        }
    }
    tokens
}

#[derive(Debug, PartialEq, Eq)]
pub struct Instruction {
    pub command: String,
    pub primitive: char,
    pub fold: bool,
}
fn error(pos: usize, msg: impl std::fmt::Display) -> String {
    format!("FAIL at position {pos}: {msg}")
}

pub fn parse(line: &str) -> Result<Vec<Instruction>, String> {
    let (code, _) = split_line(line);
    let tokens = tokenize(code);
    if tokens.is_empty() {
        return Err(error(0, "empty am-line"));
    }
    let mut tokens = tokens.iter().peekable();
    let mut instructions = Vec::new();
    while let Some((pos, token)) = tokens.next() {
        let key = match token {
            Token::Prim(key) => *key,
            Token::Adverb(c) => {
                return Err(error(*pos, format!("adverb '{c}' must follow a primitive")))
            }
            Token::Arg(arg) => {
                return Err(error(
                    *pos,
                    format!("unexpected argument '{arg}' (no preceding primitive)"),
                ))
            }
        };
        let p = primitive(key).unwrap();
        let command = if let Some((_, Token::Arg(arg))) = tokens.peek() {
            let dyadic = p.dyadic.ok_or_else(|| {
                error(
                    *pos,
                    format!("primitive '{key}' has no dyadic form (cannot take argument)"),
                )
            })?;
            let sep = if dyadic.ends_with(':') { "" } else { " " };
            let command = format!("{dyadic}{sep}{arg}");
            tokens.next();
            command
        } else {
            p.monadic
                .ok_or_else(|| {
                    error(
                        *pos,
                        format!("primitive '{key}' has no monadic form (argument required)"),
                    )
                })?
                .to_owned()
        };
        let mut fold = false;
        if let Some((adv_pos, Token::Adverb(c))) = tokens.peek() {
            if *c == '\\' {
                return Err(error(
                    *adv_pos,
                    "`\\` (backtrack) is reserved, semantics not yet specified, see TASKS #16",
                ));
            }
            if !matches!(key, '>' | 'n') {
                return Err(error(*adv_pos, format!("primitive '{key}' cannot take adverb '{c}' (not iterable; only >, n accept /fold)")));
            }
            fold = true;
            tokens.next();
        }
        instructions.push(Instruction {
            command,
            primitive: key,
            fold,
        });
    }
    Ok(instructions)
}

pub fn expand(line: &str) -> Result<String, String> {
    let (_, comment) = split_line(line);
    let parts: Vec<_> = parse(line)?
        .into_iter()
        .map(|ins| {
            if ins.fold {
                format!(
                    "{} /fold (until fixed point, max {MAX_FOLD_ITERATIONS})",
                    ins.command
                )
            } else {
                ins.command
            }
        })
        .collect();
    let joined = parts.join(" ");
    let mut result = joined
        .split(whitespace)
        .filter(|s| !s.is_empty())
        .collect::<Vec<_>>()
        .join(" ");
    if let Some(comment) = comment {
        result.push_str("  // ");
        result.push_str(comment);
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn unicode_positions() {
        assert!(expand(";?é/")
            .unwrap_err()
            .starts_with("FAIL at position 2:"));
        assert_eq!(expand(";s\u{1c}>").unwrap(), "STATUS MORE");
    }
    #[test]
    fn quoting_and_comment() {
        assert_eq!(
            expand(r#";g "a/b" // find it"#).unwrap(),
            "RG a/b  // find it"
        );
        assert_eq!(expand(r#";g "abc"#).unwrap(), "RG abc");
    }
    #[test]
    fn fold_is_an_instruction() {
        let instructions = parse(";*n/").unwrap();
        assert_eq!(instructions[0].command, "TOP");
        assert!(!instructions[0].fold);
        assert!(instructions[1].fold);
    }
}
