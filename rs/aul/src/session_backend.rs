//! Newline-delimited JSON transport for local agent processes.
use serde_json::{json, Value};
use std::io::{self, BufRead, BufReader, Write};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::{self, Receiver};
use std::thread;

pub trait Backend: Send {
    fn send(&mut self, message: Value) -> io::Result<()>;
    fn events(&self) -> &Receiver<Event>;
}

pub enum Event {
    Message(Value),
    Diagnostic(String),
    Closed,
}

pub struct StdioBackend {
    child: Child,
    input: ChildStdin,
    events: Receiver<Event>,
}

impl StdioBackend {
    pub fn spawn(command: &mut Command, name: &'static str) -> io::Result<Self> {
        let mut child = command
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()?;
        let input = child.stdin.take().expect("piped stdin");
        let output = child.stdout.take().expect("piped stdout");
        let stderr = child.stderr.take().expect("piped stderr");
        let (sender, events) = mpsc::channel();
        let diagnostics = sender.clone();
        thread::spawn(move || {
            for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                if diagnostics.send(Event::Diagnostic(line)).is_err() {
                    break;
                }
            }
        });
        thread::spawn(move || {
            for line in BufReader::new(output).lines().map_while(Result::ok) {
                let event = match serde_json::from_str(&line) {
                    Ok(message) => Event::Message(message),
                    Err(error) => Event::Diagnostic(format!("Invalid {name} event: {error}")),
                };
                if sender.send(event).is_err() {
                    break;
                }
            }
            let _ = sender.send(Event::Closed);
        });
        Ok(Self {
            child,
            input,
            events,
        })
    }
}

impl Backend for StdioBackend {
    fn send(&mut self, message: Value) -> io::Result<()> {
        serde_json::to_writer(&mut self.input, &message)?;
        self.input.write_all(b"\n")?;
        self.input.flush()
    }

    fn events(&self) -> &Receiver<Event> {
        &self.events
    }
}

impl Drop for StdioBackend {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

pub fn request(id: &str, method: &str, params: Value) -> Value {
    json!({"id": id, "method": method, "params": params})
}
