//! Factor stack and Emacs-style undo, sharing the reference's JSON state format.
use crate::shell;
use std::{fs, io, path::PathBuf};
#[derive(Clone, Debug)]
enum Value {
    Null,
    Bool(bool),
    Number(usize),
    String(String),
    Array(Vec<Value>),
    Object(Vec<(String, Value)>),
}
struct Parser<'a> {
    s: &'a [u8],
    i: usize,
}
impl<'a> Parser<'a> {
    fn ws(&mut self) {
        while self.s.get(self.i).is_some_and(u8::is_ascii_whitespace) {
            self.i += 1
        }
    }
    fn take(&mut self, b: u8) -> bool {
        self.ws();
        if self.s.get(self.i) == Some(&b) {
            self.i += 1;
            true
        } else {
            false
        }
    }
    fn token(&mut self, s: &[u8]) -> bool {
        self.ws();
        if self.s[self.i..].starts_with(s) {
            self.i += s.len();
            true
        } else {
            false
        }
    }
    fn string(&mut self) -> Option<String> {
        if !self.take(b'"') {
            return None;
        }
        let mut out = Vec::new();
        loop {
            let b = *self.s.get(self.i)?;
            self.i += 1;
            match b {
                b'"' => return String::from_utf8(out).ok(),
                b'\\' => {
                    let e = *self.s.get(self.i)?;
                    self.i += 1;
                    match e {
                        b'"' | b'\\' | b'/' => out.push(e),
                        b'n' => out.push(b'\n'),
                        b'r' => out.push(b'\r'),
                        b't' => out.push(b'\t'),
                        b'b' => out.push(8),
                        b'f' => out.push(12),
                        b'u' => {
                            let code = std::str::from_utf8(self.s.get(self.i..self.i + 4)?).ok()?;
                            self.i += 4;
                            let c = char::from_u32(u32::from_str_radix(code, 16).ok()?)?;
                            let mut buf = [0; 4];
                            out.extend_from_slice(c.encode_utf8(&mut buf).as_bytes());
                        }
                        _ => return None,
                    }
                }
                0..=31 => return None,
                _ => out.push(b),
            }
        }
    }
    fn value(&mut self, depth: u8) -> Option<Value> {
        if depth == 0 {
            return None;
        }
        self.ws();
        match *self.s.get(self.i)? {
            b'"' => self.string().map(Value::String),
            b'[' => {
                self.i += 1;
                let mut arr = Vec::new();
                if self.take(b']') {
                    return Some(Value::Array(arr));
                }
                loop {
                    arr.push(self.value(depth - 1)?);
                    if self.take(b']') {
                        return Some(Value::Array(arr));
                    }
                    if !self.take(b',') {
                        return None;
                    }
                }
            }
            b'{' => {
                self.i += 1;
                let mut obj = Vec::new();
                if self.take(b'}') {
                    return Some(Value::Object(obj));
                }
                loop {
                    let k = self.string()?;
                    if !self.take(b':') {
                        return None;
                    }
                    obj.push((k, self.value(depth - 1)?));
                    if self.take(b'}') {
                        return Some(Value::Object(obj));
                    }
                    if !self.take(b',') {
                        return None;
                    }
                }
            }
            b't' if self.token(b"true") => Some(Value::Bool(true)),
            b'f' if self.token(b"false") => Some(Value::Bool(false)),
            b'n' if self.token(b"null") => Some(Value::Null),
            b'0'..=b'9' => {
                let start = self.i;
                while self.s.get(self.i).is_some_and(u8::is_ascii_digit) {
                    self.i += 1
                }
                Some(Value::Number(
                    std::str::from_utf8(&self.s[start..self.i])
                        .ok()?
                        .parse()
                        .ok()?,
                ))
            }
            _ => None,
        }
    }
}
fn path() -> PathBuf {
    let mut p = shell::history().into_os_string();
    p.push(".stack.json");
    p.into()
}
#[derive(Default, Debug)]
struct State {
    items: Vec<String>,
    log: Vec<(String, String, bool)>,
    pending: Option<usize>,
    last: Option<String>,
}
impl State {
    fn parse(s: &str) -> Option<Self> {
        let mut p = Parser {
            s: s.as_bytes(),
            i: 0,
        };
        let Value::Object(obj) = p.value(16)? else {
            return None;
        };
        p.ws();
        if p.i != p.s.len() {
            return None;
        }
        let mut st = Self::default();
        for (k, v) in obj {
            match (k.as_str(), v) {
                ("items", Value::Array(a)) => {
                    for v in a {
                        if let Value::String(s) = v {
                            st.items.push(s)
                        } else {
                            return None;
                        }
                    }
                }
                ("log", Value::Array(a)) => {
                    for v in a {
                        let Value::Array(row) = v else { return None };
                        let [Value::String(op), Value::String(item), Value::Bool(undo)] =
                            row.as_slice()
                        else {
                            return None;
                        };
                        st.log.push((op.clone(), item.clone(), *undo));
                    }
                }
                ("pending", Value::Number(n)) => st.pending = Some(n),
                ("last", Value::String(s)) => st.last = Some(s),
                ("pending" | "last", Value::Null) => {}
                _ => {}
            }
        }
        Some(st)
    }
    fn load() -> io::Result<Self> {
        match fs::read_to_string(path()) {
            Ok(s) => Self::parse(&s).ok_or_else(|| {
                io::Error::new(
                    io::ErrorKind::InvalidData,
                    "invalid stack JSON; left unchanged",
                )
            }),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(Self::default()),
            Err(e) => Err(e),
        }
    }
    fn save(&self) -> io::Result<()> {
        let q = crate::core::json_string;
        let items = self
            .items
            .iter()
            .map(|s| q(s))
            .collect::<Vec<_>>()
            .join(",");
        let log = self
            .log
            .iter()
            .map(|(op, item, undo)| format!("[{},{},{}]", q(op), q(item), undo))
            .collect::<Vec<_>>()
            .join(",");
        let pending = self.pending.map(|n| n.to_string()).unwrap_or("null".into());
        let last = self.last.as_deref().map(q).unwrap_or("null".into());
        let p = path();
        if let Some(d) = p.parent() {
            fs::create_dir_all(d)?
        }
        let mut tmp = p.clone();
        tmp.set_extension(format!("json.{}.tmp", std::process::id()));
        fs::write(
            &tmp,
            format!(
                "{{\"items\":[{items}],\"log\":[{log}],\"pending\":{pending},\"last\":{last}}}"
            ),
        )?;
        fs::rename(tmp, p)
    }
    fn record(&mut self, op: &str, item: String, undo: bool) {
        self.log.push((op.into(), item, undo));
        if self.log.len() > 200 {
            self.log.remove(0);
            self.pending = self.pending.map(|n| n.saturating_sub(1));
        }
    }
    fn view(&self) -> String {
        format!(
            "stack ({}): {}",
            self.items.len(),
            if self.items.is_empty() {
                "empty".into()
            } else {
                self.items
                    .iter()
                    .rev()
                    .cloned()
                    .collect::<Vec<_>>()
                    .join(" · ")
            }
        )
    }
}
pub fn dispatch(w: &str, arg: &str) -> String {
    let mut st = match State::load() {
        Ok(x) => x,
        Err(e) => return format!("FAIL · {w} · {e}"),
    };
    let (label, body) = match w {
        "a" | "ADD" => {
            if arg.is_empty() {
                return format!("PARTIAL · a → ADD\nnothing added · a:<item>\n{}", st.view());
            }
            st.items.push(arg.into());
            st.record("add", arg.into(), false);
            st.pending = None;
            st.last = Some("ADD".into());
            ("a → ADD", format!("+ {arg}\n{}", st.view()))
        }
        "d" | "DROP" => {
            let Some(item) = st.items.pop() else {
                return "PARTIAL · d → DROP\nstack empty".into();
            };
            st.record("drop", item.clone(), false);
            st.pending = None;
            st.last = Some("DROP".into());
            ("d → DROP", format!("- {item}\n{}", st.view()))
        }
        _ => {
            let cursor = if st.last.as_deref() == Some("UNDO") {
                st.pending.unwrap_or(st.log.len())
            } else {
                st.log.len()
            };
            let Some((op, item, undo)) = cursor.checked_sub(1).and_then(|i| st.log.get(i)).cloned()
            else {
                return format!("PARTIAL · UNDO\nNo further undo information\n{}", st.view());
            };
            let inverse = if op == "add" { "drop" } else { "add" };
            let sign = if inverse == "drop" { "-" } else { "+" };
            let verb = if undo { "Redo" } else { "Undo" };
            if w == "UNDO?" {
                return format!("OK · UNDO?\nwould {verb} · {sign} {item}\n{}", st.view());
            }
            if inverse == "drop" {
                if st.items.last() != Some(&item) {
                    return "FAIL · UNDO · record does not match stack top; nothing changed".into();
                }
                st.items.pop();
            } else {
                st.items.push(item.clone());
            }
            st.pending = Some(cursor - 1);
            st.record(inverse, item.clone(), true);
            st.last = Some("UNDO".into());
            ("UNDO", format!("{verb} · {sign} {item}\n{}", st.view()))
        }
    };
    match st.save() {
        Ok(()) => format!("OK · {label}\n{body}"),
        Err(e) => format!("FAIL · {label} · {e}"),
    }
}
pub fn break_undo() {
    if path().is_file() {
        if let Ok(mut st) = State::load() {
            if st.last.as_deref() == Some("UNDO") {
                st.last = None;
                st.pending = None;
                let _ = st.save();
            }
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reference_json() {
        let st = State::parse(
            r#"{"items":["ā","a\"b"],"log":[["add","ā",false]],"pending":null,"last":"ADD"}"#,
        )
        .unwrap();
        assert_eq!(st.items, ["ā", "a\"b"]);
        assert_eq!(st.log.len(), 1);
    }
}
