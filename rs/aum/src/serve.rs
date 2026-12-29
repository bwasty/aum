//! `aum serve`: the phone app's host, in Rust (replaces the Python Workbench as host; TASKS #25).
//! Same contract as aum/workbench.py: GET /app/<file> serves the PWA (embedded, fixed list),
//! POST /command runs one AUM line (`aum --json LINE` in the launch folder) and answers JSON,
//! GET / is a small page whose title ends in " Workbench" (the app's probe checks that).
//! Bound to 127.0.0.1 only. Over Tailscale: `tailscale serve --https=8443 http://127.0.0.1:8765` and
//! AUM_UI_ALLOW_HOST=<machine>.<tailnet>.ts.net (comma list), exactly as for the Workbench.

use std::{
    io::{BufRead, BufReader, Read, Write},
    net::{TcpListener, TcpStream},
    path::{Path, PathBuf},
    process::{Command, Stdio},
    sync::{Arc, Mutex},
    thread,
    time::{Duration, Instant},
};

pub const DEFAULT_PORT: u16 = 8765;

const APP_FILES: &[(&str, &str, &[u8])] = &[
    ("index.html", "text/html; charset=utf-8", include_bytes!("../../../app/index.html")),
    ("app.js", "text/javascript; charset=utf-8", include_bytes!("../../../app/app.js")),
    ("aum-demo.js", "text/javascript; charset=utf-8", include_bytes!("../../../app/aum-demo.js")),
    ("aum-demo-data.js", "text/javascript; charset=utf-8", include_bytes!("../../../app/aum-demo-data.js")),
    ("sw.js", "text/javascript; charset=utf-8", include_bytes!("../../../app/sw.js")),
    ("manifest.webmanifest", "application/manifest+json", include_bytes!("../../../app/manifest.webmanifest")),
    ("icon-180.png", "image/png", include_bytes!("../../../app/icon-180.png")),
    ("icon-192.png", "image/png", include_bytes!("../../../app/icon-192.png")),
    ("icon-512.png", "image/png", include_bytes!("../../../app/icon-512.png")),
];

const APP_CSP: &str = "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self'; \
manifest-src 'self'; worker-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
const PAGE_CSP: &str = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
const PAGE: &str = "<!doctype html><meta charset=utf-8><title>aum · Workbench</title>\
<body style=\"font:16px system-ui;background:#141513;color:#f2f2e9;padding:2em\">\
<p>aum serve is running. The phone app: <a style=\"color:#c5e7a9\" href=\"/app/\">/app/</a></p>";

/// The static file for GET /app/<name>; "" is index.html. Fixed list: no traversal, no listing.
pub fn app_file(name: &str) -> Option<(&'static str, &'static [u8])> {
    let name = if name.is_empty() { "index.html" } else { name };
    APP_FILES.iter().find(|(n, _, _)| *n == name).map(|(_, t, b)| (*t, *b))
}

/// POST /command: no Origin (native client) or the loopback page; a browser on an allowed host only as
/// https://<that host>, and only when the Host header is that same host (the PWA served from /app/).
pub fn origin_ok(origin: Option<&str>, host: &str, loopback: &str, allow: &[String]) -> bool {
    match origin {
        None => true,
        Some(o) => o == format!("http://{loopback}") || (allow.iter().any(|a| a == host) && o == format!("https://{host}")),
    }
}

pub fn allowed_hosts(value: &str) -> Vec<String> {
    value
        .split(',')
        .map(str::trim)
        .filter(|h| !h.is_empty() && !h.chars().any(char::is_whitespace))
        .map(String::from)
        .collect()
}

pub fn run(args: &[String]) -> i32 {
    let port = match args {
        [] => DEFAULT_PORT,
        [flag, value] if flag == "--port" => match value.parse() {
            Ok(p) => p,
            Err(_) => {
                eprintln!("aum serve: --port needs a number");
                return 2;
            }
        },
        _ => {
            eprintln!("usage: aum serve [--port N]");
            return 2;
        }
    };
    let listener = match TcpListener::bind(("127.0.0.1", port)) {
        Ok(l) => l,
        Err(e) => {
            eprintln!("aum serve: 127.0.0.1:{port}: {e}");
            return 2;
        }
    };
    let root = std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    let allow = allowed_hosts(&std::env::var("AUM_UI_ALLOW_HOST").unwrap_or_default());
    let exe = std::env::current_exe().unwrap_or_else(|_| PathBuf::from("aum"));
    let lock = Arc::new(Mutex::new(()));
    println!("http://127.0.0.1:{port}/  (phone app: /app/)");
    for stream in listener.incoming().flatten() {
        let (root, allow, exe, lock) = (root.clone(), allow.clone(), exe.clone(), lock.clone());
        thread::spawn(move || {
            let _ = handle(stream, port, &root, &allow, &exe, &lock);
        });
    }
    0
}

fn respond(s: &mut TcpStream, status: &str, ctype: &str, body: &[u8], csp: &str, extra: &str) -> std::io::Result<()> {
    write!(
        s,
        "HTTP/1.1 {status}\r\nContent-Type: {ctype}\r\nContent-Length: {}\r\nCache-Control: no-store\r\n\
X-Content-Type-Options: nosniff\r\nContent-Security-Policy: {csp}\r\n{extra}Connection: close\r\n\r\n",
        body.len()
    )?;
    s.write_all(body)
}

fn handle(mut s: TcpStream, port: u16, root: &Path, allow: &[String], exe: &Path, lock: &Mutex<()>) -> std::io::Result<()> {
    s.set_read_timeout(Some(Duration::from_secs(10)))?;
    let mut r = BufReader::new(s.try_clone()?);
    let mut start = String::new();
    r.read_line(&mut start)?;
    let mut parts = start.split_whitespace();
    let (method, target) = (parts.next().unwrap_or(""), parts.next().unwrap_or(""));
    let (mut host, mut origin, mut ctype, mut length) = (String::new(), None, String::new(), 0usize);
    loop {
        let mut line = String::new();
        if r.read_line(&mut line)? == 0 || line == "\r\n" || line == "\n" {
            break;
        }
        if let Some((k, v)) = line.split_once(':') {
            let v = v.trim().to_string();
            match k.trim().to_ascii_lowercase().as_str() {
                "host" => host = v,
                "origin" => origin = Some(v),
                "content-type" => ctype = v.split(';').next().unwrap_or("").trim().to_ascii_lowercase(),
                "content-length" => length = v.parse().unwrap_or(0),
                _ => {}
            }
        }
    }
    let path = target.split('?').next().unwrap_or("");
    let loopback = format!("127.0.0.1:{port}");
    match method {
        "GET" if path == "/" => respond(&mut s, "200 OK", "text/html; charset=utf-8", PAGE.as_bytes(), PAGE_CSP, ""),
        "GET" if path == "/app" => respond(&mut s, "301 Moved Permanently", "text/plain", b"", PAGE_CSP, "Location: /app/\r\n"),
        "GET" if path.starts_with("/app/") => match app_file(&path[5..]) {
            Some((t, b)) => respond(&mut s, "200 OK", t, b, APP_CSP, ""),
            None => respond(&mut s, "404 Not Found", "text/plain", b"not found", PAGE_CSP, ""),
        },
        "POST" if path == "/command"
            && (host == loopback || allow.contains(&host))
            && origin_ok(origin.as_deref(), &host, &loopback, allow)
            && ctype == "application/json" =>
        {
            let result = if !(1..=4096).contains(&length) {
                fail("command", "Enter a command under 4 KB.")
            } else {
                let mut body = vec![0; length];
                r.read_exact(&mut body)?;
                match serde_json::from_slice::<serde_json::Value>(&body).ok().and_then(|v| v.get("line")?.as_str().map(String::from)) {
                    None => fail("command", "Enter a command."),
                    Some(line) => {
                        let _guard = lock.lock();
                        command(exe, root, &line)
                    }
                }
            };
            respond(&mut s, "200 OK", "application/json; charset=utf-8", result.to_string().as_bytes(), PAGE_CSP, "")
        }
        "POST" => respond(&mut s, "403 Forbidden", "text/plain", b"forbidden", PAGE_CSP, ""),
        _ => respond(&mut s, "404 Not Found", "text/plain", b"not found", PAGE_CSP, ""),
    }
}

fn fail(word: &str, message: &str) -> serde_json::Value {
    serde_json::json!({"status": "FAIL", "heading": format!("FAIL · {word}"), "message": message, "suggestion": null})
}

/// One AUM line as `aum --json LINE` in the launch folder (like the Workbench). No agent turns: no TTY and
/// no AUM_AGENT_YES, so aum's y/N gate refuses anything that would need one.
fn command(exe: &Path, root: &Path, line: &str) -> serde_json::Value {
    let word = line.split_whitespace().next().unwrap_or("command").split(':').next().unwrap_or("command").to_string();
    if word.is_empty() {
        return fail("command", "Enter a command.");
    }
    if word == "ui" || word == "serve" {
        return fail(&word, "The host is already running here. Use aum ui in a terminal.");
    }
    let child = Command::new(exe)
        .args(["--json", line])
        .current_dir(root)
        .env_remove("AUM_AGENT_YES")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn();
    let mut child = match child {
        Ok(c) => c,
        Err(e) => return fail(&word, &format!("aum did not start: {e}")),
    };
    let deadline = Instant::now() + Duration::from_secs(65);
    loop {
        match child.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) if Instant::now() < deadline => thread::sleep(Duration::from_millis(20)),
            _ => {
                let _ = child.kill();
                return fail(&word, "aum took too long.");
            }
        }
    }
    let mut out = String::new();
    if let Some(mut o) = child.stdout.take() {
        let _ = o.read_to_string(&mut out);
    }
    let data: serde_json::Value = match out.lines().last().and_then(|l| serde_json::from_str(l).ok()) {
        Some(v) => v,
        None => return fail(&word, "aum returned no result."),
    };
    let text = data["text"].as_str().unwrap_or("");
    let (first, body) = text.split_once('\n').unwrap_or((text, ""));
    let code = data["code"].as_str().unwrap_or("OK");
    let status = if matches!(code, "OK" | "PARTIAL" | "FAIL") { code } else { "OK" }; // EXIT: the shell's own bye
    serde_json::json!({"status": status, "kind": "text", "heading": first, "context": "aum",
        "message": body.trim(), "suggestion": data["suggestion"]})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn app_files_fixed_list() {
        assert!(app_file("").is_some());
        assert!(app_file("app.js").is_some());
        assert!(app_file("../Cargo.toml").is_none());
        assert!(app_file("missing.js").is_none());
    }

    #[test]
    fn origins() {
        let allow = allowed_hosts("mac.tail.ts.net, ,bad host");
        assert_eq!(allow, vec!["mac.tail.ts.net".to_string()]);
        let lb = "127.0.0.1:8765";
        assert!(origin_ok(None, lb, lb, &allow));
        assert!(origin_ok(Some("http://127.0.0.1:8765"), lb, lb, &allow));
        assert!(origin_ok(Some("https://mac.tail.ts.net"), "mac.tail.ts.net", lb, &allow));
        assert!(!origin_ok(Some("https://bwasty.github.io"), "mac.tail.ts.net", lb, &allow));
        assert!(!origin_ok(Some("http://mac.tail.ts.net"), "mac.tail.ts.net", lb, &allow));
        assert!(!origin_ok(Some("https://other.ts.net"), "other.ts.net", lb, &allow));
    }
}
