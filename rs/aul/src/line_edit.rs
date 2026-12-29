//! Minimal dependency-free Unix terminal editor shared by all three REPLs.
//! Piped input is deliberately unchanged. Raw-ish mode is scoped to one read;
//! the terminal is restored before dispatching commands.
use std::{
    env, fs,
    io::{self, IsTerminal, Read, Write},
    path::PathBuf,
    process::{Command, Stdio},
};

#[derive(Clone, Copy)]
pub enum Mode {
    Aum,
    Am,
    Shell,
}
impl Mode {
    fn prompt(self) -> &'static str {
        match self {
            Self::Aum => "aum> ",
            Self::Am => "am> ",
            Self::Shell => "aumsh> ",
        }
    }
    fn history_path(self) -> PathBuf {
        let (var, default) = match self {
            Self::Am => ("AM_HISTFILE", ".am_history"),
            Self::Aum | Self::Shell => ("AUM_HISTFILE", ".aum_history"),
        };
        env::var_os(var)
            .map(PathBuf::from)
            .unwrap_or_else(|| crate::shell::home().join(default))
    }
    fn complete(self, before: &str) -> (usize, Vec<String>) {
        match self {
            Self::Aum => crate::core::completions(before),
            Self::Shell => crate::shell::completions(before),
            Self::Am => {
                if let Some(plain) = before.strip_prefix('\\') {
                    let (start, words) = crate::core::completions(plain);
                    return (start + 1, words);
                }
                let start = before.rfind(char::is_whitespace).map_or(0, |i| i + 1);
                let prefix = &before[start..];
                let words = crate::am::PRIMITIVES
                    .iter()
                    .map(|p| p.key.to_string())
                    .filter(|s| s.starts_with(prefix))
                    .collect();
                (start, words)
            }
        }
    }
}

struct TerminalMode(String);
impl TerminalMode {
    fn enter() -> Option<Self> {
        let saved = Command::new("stty")
            .arg("-g")
            .stdin(Stdio::inherit())
            .output()
            .ok()?;
        if !saved.status.success() {
            return None;
        }
        let guard = Self(String::from_utf8(saved.stdout).ok()?.trim().into());
        let status = Command::new("stty")
            .args([
                "-icanon", "-echo", "-isig", "-ixon", "min", "0", "time", "1",
            ])
            .stdin(Stdio::inherit())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
            .ok()?;
        status.success().then_some(guard)
    }
}
impl Drop for TerminalMode {
    fn drop(&mut self) {
        let _ = Command::new("stty")
            .arg(&self.0)
            .stdin(Stdio::inherit())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
    }
}

#[derive(Default)]
struct Buffer {
    chars: Vec<char>,
    cursor: usize,
}
impl Buffer {
    fn set(&mut self, s: &str) {
        self.chars = s.chars().collect();
        self.cursor = self.chars.len()
    }
    fn text(&self) -> String {
        self.chars.iter().collect()
    }
    fn before(&self) -> String {
        self.chars[..self.cursor].iter().collect()
    }
    fn insert(&mut self, c: char) {
        self.chars.insert(self.cursor, c);
        self.cursor += 1
    }
    fn backspace(&mut self) {
        if self.cursor > 0 {
            self.cursor -= 1;
            self.chars.remove(self.cursor);
        }
    }
    fn delete(&mut self) {
        if self.cursor < self.chars.len() {
            self.chars.remove(self.cursor);
        }
    }
    fn complete(&mut self, mode: Mode) -> Vec<String> {
        let before = self.before();
        let (start, options) = mode.complete(&before);
        if options.is_empty() {
            return options;
        }
        let common = common_prefix(&options);
        let start = before[..start].chars().count();
        let replacement = if options.len() == 1 && !matches!(mode, Mode::Am) {
            common + " "
        } else {
            common
        };
        if replacement.chars().count() > self.cursor - start {
            self.chars.splice(start..self.cursor, replacement.chars());
            self.cursor = start + replacement.chars().count();
        }
        options
    }
}
fn common_prefix(words: &[String]) -> String {
    let Some(first) = words.first() else {
        return String::new();
    };
    let mut prefix = first.clone();
    for word in &words[1..] {
        let n = prefix
            .chars()
            .zip(word.chars())
            .take_while(|(a, b)| a == b)
            .count();
        prefix = prefix.chars().take(n).collect();
    }
    prefix
}
fn redraw(out: &mut impl Write, prompt: &str, b: &Buffer) -> io::Result<()> {
    write!(out, "\r\x1b[2K{prompt}{}", b.text())?;
    let tail = b.chars.len() - b.cursor;
    if tail > 0 {
        write!(out, "\x1b[{tail}D")?
    }
    out.flush()
}
fn byte(input: &mut impl Read) -> io::Result<Option<u8>> {
    let mut b = [0];
    match input.read(&mut b)? {
        0 => Ok(None),
        _ => Ok(Some(b[0])),
    }
}
enum Key {
    Char(char),
    Enter,
    Interrupt,
    Eof,
    Backspace,
    Delete,
    Left,
    Right,
    Up,
    Down,
    Home,
    End,
    Tab,
    Clear,
    Kill,
    Ignore,
}
fn key(input: &mut impl Read) -> io::Result<Key> {
    let Some(c) = byte(input)? else {
        return Ok(Key::Ignore);
    };
    Ok(match c {
        b'\r' | b'\n' => Key::Enter,
        3 => Key::Interrupt,
        4 => Key::Eof,
        8 | 127 => Key::Backspace,
        1 => Key::Home,
        5 => Key::End,
        2 => Key::Left,
        6 => Key::Right,
        16 => Key::Up,
        14 => Key::Down,
        9 => Key::Tab,
        21 => Key::Clear,
        11 => Key::Kill,
        27 => {
            // CSI/SS3 sequences used by conventional macOS/Linux terminals.
            match byte(input)? {
                Some(b'[' | b'O') => match byte(input)? {
                    Some(b'A') => Key::Up,
                    Some(b'B') => Key::Down,
                    Some(b'C') => Key::Right,
                    Some(b'D') => Key::Left,
                    Some(b'H') => Key::Home,
                    Some(b'F') => Key::End,
                    Some(n @ (b'1' | b'3' | b'4' | b'7' | b'8')) => {
                        // Consume a tilde sequence without interpreting arbitrary escape bytes as input.
                        match (n, byte(input)?) {
                            (b'3', Some(b'~')) => Key::Delete,
                            (b'1' | b'7', Some(b'~')) => Key::Home,
                            (b'4' | b'8', Some(b'~')) => Key::End,
                            _ => Key::Ignore,
                        }
                    }
                    _ => Key::Ignore,
                },
                _ => Key::Ignore,
            }
        }
        32..=126 => Key::Char(c as char),
        0xC2..=0xF4 => {
            let n = if c < 0xE0 {
                2
            } else if c < 0xF0 {
                3
            } else {
                4
            };
            let mut s = [0u8; 4];
            s[0] = c;
            input.read_exact(&mut s[1..n])?;
            std::str::from_utf8(&s[..n])
                .ok()
                .and_then(|s| s.chars().next())
                .map(Key::Char)
                .unwrap_or(Key::Ignore)
        }
        _ => Key::Ignore,
    })
}

pub enum ReadLine {
    Line(String),
    Interrupted,
    Eof,
}
pub struct Editor {
    mode: Mode,
    history: Vec<String>,
    interactive: bool,
}
impl Editor {
    pub fn new(mode: Mode) -> Self {
        let history = fs::read_to_string(mode.history_path()).unwrap_or_default();
        let history: Vec<_> = history
            .lines()
            .rev()
            .take(1000)
            .collect::<Vec<_>>()
            .into_iter()
            .rev()
            .map(str::to_string)
            .collect();
        Self {
            mode,
            history,
            interactive: io::stdin().is_terminal() && io::stdout().is_terminal(),
        }
    }
    pub fn remember(&mut self, line: &str) {
        if line.trim().is_empty() {
            return;
        }
        self.history.push(line.into());
        if self.history.len() > 1000 {
            self.history.remove(0);
        }
        let path = self.mode.history_path();
        if let Ok(mut f) = fs::OpenOptions::new().create(true).append(true).open(path) {
            let _ = writeln!(f, "{line}");
        }
    }
    pub fn read(&mut self) -> ReadLine {
        if self.interactive {
            if let Some(_guard) = TerminalMode::enter() {
                return self
                    .read_edited(&mut io::stdin().lock(), &mut io::stdout().lock())
                    .unwrap_or(ReadLine::Eof);
            }
            print!("{}", self.mode.prompt());
            let _ = io::stdout().flush();
        }
        let mut line = String::new();
        match io::stdin().read_line(&mut line) {
            Ok(0) | Err(_) => ReadLine::Eof,
            Ok(_) => ReadLine::Line(line.trim_end_matches(['\r', '\n']).into()),
        }
    }
    fn read_edited(&self, input: &mut impl Read, out: &mut impl Write) -> io::Result<ReadLine> {
        let mut b = Buffer::default();
        let mut history_index = self.history.len();
        let mut draft = String::new();
        redraw(out, self.mode.prompt(), &b)?;
        loop {
            match key(input)? {
                Key::Enter => {
                    writeln!(out)?;
                    return Ok(ReadLine::Line(b.text()));
                }
                Key::Interrupt => {
                    writeln!(out, "^C")?;
                    return Ok(ReadLine::Interrupted);
                }
                Key::Eof if b.chars.is_empty() => {
                    writeln!(out)?;
                    return Ok(ReadLine::Eof);
                }
                Key::Eof | Key::Delete => b.delete(),
                Key::Backspace => b.backspace(),
                Key::Left => b.cursor = b.cursor.saturating_sub(1),
                Key::Right => b.cursor = (b.cursor + 1).min(b.chars.len()),
                Key::Home => b.cursor = 0,
                Key::End => b.cursor = b.chars.len(),
                Key::Clear => b.set(""),
                Key::Kill => b.chars.truncate(b.cursor),
                Key::Char(c) => b.insert(c),
                Key::Up => {
                    if history_index == self.history.len() {
                        draft = b.text()
                    }
                    if history_index > 0 {
                        history_index -= 1;
                        b.set(&self.history[history_index])
                    }
                }
                Key::Down => {
                    if history_index < self.history.len() {
                        history_index += 1;
                        b.set(self.history.get(history_index).unwrap_or(&draft))
                    }
                }
                Key::Tab => {
                    let options = b.complete(self.mode);
                    if options.len() > 1 {
                        writeln!(out, "\n{}", options.join("  "))?
                    } else if options.is_empty() {
                        write!(out, "\x07")?
                    }
                }
                Key::Ignore => continue,
            }
            redraw(out, self.mode.prompt(), &b)?;
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn editing_unicode_and_common_prefix() {
        let mut b = Buffer::default();
        b.set("āum");
        b.cursor = 1;
        b.backspace();
        b.insert('a');
        assert_eq!(b.text(), "aum");
        assert_eq!(
            common_prefix(&["summary".into(), "summarize".into()]),
            "summar"
        );
    }
    #[test]
    fn history_and_completion() {
        let editor = Editor {
            mode: Mode::Aum,
            history: vec!["version".into()],
            interactive: true,
        };
        let mut out = Vec::new();
        let mut keys = &b"\x1b[A\n"[..];
        assert!(
            matches!(editor.read_edited(&mut keys,&mut out).unwrap(),ReadLine::Line(s) if s=="version")
        );
        let mut keys = &b"summ\t\n"[..];
        assert!(
            matches!(editor.read_edited(&mut keys,&mut out).unwrap(),ReadLine::Line(s) if s=="summary ")
        );
    }
}
