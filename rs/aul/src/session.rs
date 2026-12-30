mod acp;
pub mod history;

use crate::session_backend::{request, Backend, Event, StdioBackend};
use serde_json::{json, Value};
use std::collections::VecDeque;
use std::fs::{self, File, OpenOptions};
use std::io::{self, Write};
use std::path::PathBuf;
use std::process::Command;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

fn now() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis()
}

struct Transcript {
    file: File,
    path: PathBuf,
}

impl Transcript {
    fn directory() -> io::Result<PathBuf> {
        let state = std::env::var_os("XDG_STATE_HOME")
            .filter(|value| !value.is_empty())
            .map(PathBuf::from)
            .or_else(|| std::env::home_dir().map(|home| home.join(".local/state")))
            .ok_or_else(|| io::Error::other("Set XDG_STATE_HOME to store AUM sessions"))?;
        Ok(state.join("aum/sessions"))
    }

    fn open() -> io::Result<Self> {
        let directory = Self::directory()?;
        fs::create_dir_all(&directory)?;
        let date = Command::new("date").arg("+%F").output()?;
        if !date.status.success() {
            return Err(io::Error::other("Could not date the AUM session"));
        }
        let date = String::from_utf8_lossy(&date.stdout);
        let path = directory.join(format!(
            "{}-{}-{}.jsonl",
            date.trim(),
            std::process::id(),
            now()
        ));
        let mut options = OpenOptions::new();
        options.create_new(true).write(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            options.mode(0o600);
        }
        Ok(Self {
            file: options.open(&path)?,
            path,
        })
    }

    fn record(&mut self, kind: &str, data: Value) -> io::Result<()> {
        serde_json::to_writer(
            &mut self.file,
            &json!({"timestamp_ms": now(), "type": kind, "data": data}),
        )?;
        self.file.write_all(b"\n")
    }
}

pub struct Entry {
    pub label: &'static str,
    id: Option<String>,
    pub text: String,
    pub collapsed: bool,
}

#[derive(Clone, Copy, PartialEq, Eq, serde::Deserialize, serde::Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ApprovalMode {
    Auto,
    Ask,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Agent {
    Codex,
    Grok,
    /// Alethe light: the OpenClaw Gateway through `openclaw acp` (ACP bridge).
    Claw,
}

impl Agent {
    fn name(self) -> &'static str {
        match self {
            Self::Codex => "codex",
            Self::Grok => "grok",
            Self::Claw => "claw",
        }
    }

    /// The folder sent in ACP session/new. OpenClaw checks it on the Gateway host, which may be a
    /// container that cannot see this machine's paths: AUM_CLAW_CWD overrides it for claw.
    fn acp_cwd(self, local: &std::path::Path) -> String {
        if self == Self::Claw {
            if let Some(dir) = std::env::var("AUM_CLAW_CWD").ok().filter(|v| !v.is_empty()) {
                return dir;
            }
        }
        local.display().to_string()
    }

    /// Codex speaks its app-server protocol; Grok Build and OpenClaw speak ACP.
    fn is_acp(self) -> bool {
        matches!(self, Self::Grok | Self::Claw)
    }

    fn spawn(self) -> io::Result<StdioBackend> {
        match self {
            Self::Codex => StdioBackend::spawn(Command::new("codex").arg("app-server"), "Codex"),
            Self::Grok => StdioBackend::spawn(
                Command::new(std::env::var("AUM_GROK_BIN").ok().filter(|v| !v.is_empty()).unwrap_or_else(|| "grok".into()))
                    .args(["--no-auto-update", "agent", "stdio"])
                    .env_remove("XAI_API_KEY"),
                "Grok",
            )
            .map_err(|error| {
                if error.kind() == io::ErrorKind::NotFound {
                    io::Error::new(error.kind(), "Grok Build CLI (grok) was not found on PATH; set AUM_GROK_BIN to its full path")
                } else {
                    error
                }
            }),
            // A fresh Gateway session per run by default (Alethe: same agent, workspace and memory, not
            // the main chat). AUM_CLAW_SESSION=agent:main:main attaches to an existing session key.
            Self::Claw => {
                let mut command = Command::new(
                    std::env::var("AUM_CLAW_BIN").ok().filter(|v| !v.is_empty()).unwrap_or_else(|| "openclaw".into()),
                );
                command.arg("acp");
                if let Some(key) = std::env::var("AUM_CLAW_SESSION").ok().filter(|v| !v.is_empty()) {
                    command.args(["--session", &key]);
                }
                StdioBackend::spawn(&mut command, "OpenClaw").map_err(|error| {
                    if error.kind() == io::ErrorKind::NotFound {
                        io::Error::new(error.kind(), "OpenClaw CLI (openclaw) was not found on PATH")
                    } else {
                        error
                    }
                })
            }
        }
    }
}

pub struct Session {
    pub cwd: PathBuf,
    agent: Agent,
    pub approval_mode: Option<ApprovalMode>,
    acp_message_entry: Option<usize>,
    backend: Option<Box<dyn Backend>>,
    transcript: Transcript,
    entries: Vec<Entry>,
    visible_from: usize,
    approvals: VecDeque<Value>,
    thread: Option<String>,
    turn: Option<String>,
    pending: Option<String>,
    pub active: bool,
    interrupt_pending: bool,
    pub model: String,
    pub tasks: String,
    last_tasks_refresh: Instant,
}

impl Session {
    pub fn default_agent() -> String {
        std::env::var("AUM_AGENT")
            .ok()
            .filter(|name| !name.is_empty())
            .unwrap_or_else(|| "codex".into())
    }

    pub fn open(agent: Option<&str>) -> io::Result<Self> {
        Self::open_with_mode(agent, None)
    }

    pub fn open_with_mode(
        agent: Option<&str>,
        approval_mode: Option<ApprovalMode>,
    ) -> io::Result<Self> {
        let agent = agent
            .filter(|name| !name.is_empty())
            .map(str::to_owned)
            .unwrap_or_else(Self::default_agent);
        let agent = agent.as_str();
        let agent = match agent {
            "codex" => Agent::Codex,
            "grok" => Agent::Grok,
            "claw" | "alethe" => Agent::Claw,
            name => {
                return Err(io::Error::other(format!(
                    "unknown harness backend {name:?}; use codex, grok or claw"
                )))
            }
        };
        let cwd = std::env::current_dir()?;
        let mut transcript = Transcript::open()?;
        transcript.record("session", json!({"cwd": cwd, "backend": agent.name()}))?;
        let mut session = Self {
            cwd,
            agent,
            approval_mode: if agent == Agent::Claw {
                None
            } else {
                approval_mode
            },
            acp_message_entry: None,
            backend: None,
            transcript,
            entries: Vec::new(),
            visible_from: 0,
            approvals: VecDeque::new(),
            thread: None,
            turn: None,
            pending: None,
            active: false,
            interrupt_pending: false,
            model: "default".into(),
            tasks: String::new(),
            last_tasks_refresh: Instant::now(),
        };
        session.refresh_tasks();
        Ok(session)
    }

    pub fn agent(&self) -> &'static str {
        self.agent.name()
    }

    pub fn id(&self) -> &str {
        self.transcript
            .path
            .file_name()
            .and_then(|name| name.to_str())
            .expect("generated session filename")
    }

    pub fn poll(&mut self) -> io::Result<bool> {
        let mut updated = false;
        if self.last_tasks_refresh.elapsed() >= Duration::from_secs(2) {
            self.refresh_tasks();
            self.last_tasks_refresh = Instant::now();
            updated = true;
        }
        for _ in 0..128 {
            let Some(event) = self
                .backend
                .as_ref()
                .and_then(|backend| backend.events().try_recv().ok())
            else {
                break;
            };
            self.handle(event)?;
            updated = true;
        }
        Ok(updated)
    }

    pub fn trace(&self) -> io::Result<Value> {
        crate::session_trace::read(&self.transcript.path)
    }

    pub fn export_trace(&self) -> io::Result<PathBuf> {
        let path = self
            .transcript
            .path
            .with_extension(format!("trace-{}.json", now()));
        let mut options = OpenOptions::new();
        options.create_new(true).write(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            options.mode(0o600);
        }
        let trace = self.trace()?;
        let mut file = options.open(&path)?;
        if let Err(error) = serde_json::to_writer_pretty(&mut file, &trace)
            .map_err(io::Error::from)
            .and_then(|()| file.write_all(b"\n"))
        {
            drop(file);
            let _ = fs::remove_file(&path);
            return Err(error);
        }
        Ok(path)
    }

    pub fn visible_entries(&self) -> &[Entry] {
        &self.entries[self.visible_from..]
    }

    pub fn toggle_visible_tools(&mut self) {
        let visible = &mut self.entries[self.visible_from..];
        let expand = visible
            .iter()
            .any(|entry| entry.label == "tool" && entry.collapsed);
        for entry in visible.iter_mut().filter(|entry| entry.label == "tool") {
            entry.collapsed = !expand;
        }
    }

    pub fn approval_id(&self) -> Option<&Value> {
        self.approvals.front().map(|approval| &approval["id"])
    }

    pub fn approval(&self) -> Option<(&Value, String)> {
        let approval = self.approvals.front()?;
        let params = &approval["params"];
        if self.agent.is_acp() {
            return Some((&approval["id"], acp::permission_details(params)));
        }
        let mut details = params.to_string();
        if let Some(item) = self
            .entries
            .iter()
            .find(|entry| entry.id.as_deref().is_some_and(|id| params["itemId"] == id))
        {
            details.push('\n');
            details.push_str(&item.text);
        }
        Some((&approval["id"], details))
    }

    fn send(&mut self, message: Value) -> io::Result<()> {
        self.backend
            .as_mut()
            .expect("connected backend")
            .send(message)
    }

    fn add(&mut self, label: &'static str, text: &str) {
        self.entries.push(Entry {
            label,
            id: None,
            text: text.into(),
            collapsed: false,
        });
    }

    fn refresh_tasks(&mut self) {
        self.tasks = crate::core::tasks_preview(&self.cwd);
    }

    pub fn submit(&mut self, line: String) -> io::Result<()> {
        if line.is_empty() {
            return Ok(());
        }
        if line == "clear" {
            self.visible_from = self.entries.len();
            return self.transcript.record("clear", Value::Null);
        }
        if !self.approvals.is_empty() {
            if let Err(error) = self.approve(&line) {
                if self.agent.is_acp() && error.kind() == io::ErrorKind::InvalidInput {
                    self.add("aum", &error.to_string());
                } else {
                    return Err(error);
                }
            }
            return Ok(());
        }
        // In the harness only `;` lines run in aum (no model): `;s`, `;n`, `;def x`. Everything else is
        // for the agent, including words aum also knows (`confirm`, `push it`), so replies always reach it.
        let text = line.trim_start();
        if text.starts_with(';') {
            return self.run_local(text);
        }
        if self.active {
            self.add("aum", "A turn is running. Ctrl-C interrupts it.");
        } else if let Err(error) = self.submit_prompt(line) {
            if self.active {
                return Err(error);
            }
            self.add("aum", &format!("Could not start {}: {error}", self.agent()));
        }
        Ok(())
    }

    pub fn submit_local(&mut self, line: &str) -> io::Result<()> {
        if !line.starts_with(';') {
            return Err(io::Error::other("Local AUM input must start with ;"));
        }
        self.add("you", line);
        self.run_local(line)
    }

    fn run_local(&mut self, line: &str) -> io::Result<()> {
        // Accept the spelled-out definition lookup alongside the dense form ;?word.
        let command = line.strip_prefix(";def ").map_or(line, |_| &line[1..]);
        let output = crate::core::dispatch_local(command)
            .unwrap_or_else(|| "PARTIAL · aum · no local result".into());
        self.transcript
            .record("aum", json!({"command": line, "output": output}))?;
        self.add("aum", &output);
        self.refresh_tasks();
        Ok(())
    }

    pub fn record_desktop_output(&mut self, line: &str, output: &str) -> io::Result<()> {
        self.transcript
            .record("aum", json!({"command": line, "output": output}))?;
        self.add("you", line);
        self.add("aum", output);
        Ok(())
    }

    /// Send explicit prompt input without interpreting it as an AUM command or approval.
    pub fn submit_prompt(&mut self, line: String) -> io::Result<()> {
        self.submit_prompt_as(line, None)
    }

    pub fn submit_prompt_as(&mut self, line: String, display: Option<String>) -> io::Result<()> {
        if line.trim().is_empty() {
            return Ok(());
        }
        if self.active || !self.approvals.is_empty() {
            return Err(io::Error::other("A turn is already running"));
        }
        let visible = display.as_deref().unwrap_or(&line);
        self.transcript.record("prompt", json!(visible))?;
        self.add("you", visible);
        self.pending = Some(line);
        self.active = true;
        let result = self.start_prompt();
        if result.is_err() {
            self.backend = None;
            self.thread = None;
            self.finish_turn();
            self.transcript.record("backend_closed", Value::Null)?;
        }
        result
    }

    fn start_prompt(&mut self) -> io::Result<()> {
        if self.thread.is_some() {
            return self.start_turn();
        }
        self.backend = Some(Box::new(self.agent.spawn()?));
        if self.agent.is_acp() {
            return self.acp_initialize();
        }
        self.send(request(
            "init",
            "initialize",
            json!({
                "clientInfo": {"name": "aum", "version": env!("CARGO_PKG_VERSION")}
            }),
        ))
    }

    /// Bind a decision to the exact request displayed by the caller.
    pub fn approve_pending(&mut self, id: &Value, answer: &str) -> io::Result<()> {
        if self.approval_id() != Some(id) {
            return Err(io::Error::other(
                "This approval request is no longer pending",
            ));
        }
        match answer {
            "." | ".." | "..." => self.approve("."),
            "n" => self.approve("n"),
            _ => Err(io::Error::other("Invalid approval answer")),
        }
    }

    fn start_turn(&mut self) -> io::Result<()> {
        if self.agent.is_acp() {
            return self.acp_start_turn();
        }
        if let Some(prompt) = self.pending.take() {
            let params =
                json!({"threadId": self.thread, "input": [{"type": "text", "text": prompt}]});
            self.send(request("turn", "turn/start", params))?;
        }
        Ok(())
    }

    fn finish_turn(&mut self) {
        self.active = false;
        self.acp_message_entry = None;
        self.interrupt_pending = false;
        self.pending = None;
        self.turn = None;
        self.approvals.clear();
        self.refresh_tasks();
    }

    pub fn interrupt(&mut self) -> io::Result<()> {
        if self.agent.is_acp() && self.active && self.pending.is_none() {
            self.acp_interrupt()?;
        } else if self.turn.is_some() {
            let params = json!({"threadId": self.thread, "turnId": self.turn});
            self.send(request("interrupt", "turn/interrupt", params))?;
            self.add("aum", "Interrupt requested.");
        } else if self.pending.is_some() {
            self.backend = None;
            self.thread = None;
            self.finish_turn();
            self.add("aum", "Stopped before the turn started.");
        } else if self.active {
            self.interrupt_pending = true;
        }
        self.transcript.record("interrupt", Value::Null)
    }

    fn approve(&mut self, input: &str) -> io::Result<()> {
        let Some(approval) = self.approvals.front() else {
            return Ok(());
        };
        let allow = match input {
            "y" | "." => true,
            "n" => false,
            _ => {
                self.add("aum", "Answer the approval with y, n, or .");
                return Ok(());
            }
        };
        if self.agent.is_acp() {
            return self.acp_approve(allow);
        }
        let params = &approval["params"];
        let result = if approval["method"] == "item/permissions/requestApproval" {
            let permissions = if allow {
                params["permissions"].clone()
            } else {
                json!({})
            };
            json!({"permissions": permissions, "scope": "turn"})
        } else {
            let choices = params["availableDecisions"].as_array();
            let decision = if allow {
                "accept"
            } else if choices.is_some_and(|choices| {
                !choices.iter().any(|choice| choice == "decline")
                    && choices.iter().any(|choice| choice == "cancel")
            }) {
                "cancel"
            } else {
                "decline"
            };
            if let Some(choices) = choices {
                if !choices.iter().any(|choice| choice == decision) {
                    self.add(
                        "aum",
                        "That answer is unavailable for this request. Ctrl-C interrupts the turn.",
                    );
                    return Ok(());
                }
            }
            json!({"decision": decision})
        };
        let reply = json!({"id": approval["id"], "result": result});
        self.transcript.record("approval", reply.clone())?;
        self.send(reply)?;
        self.approvals.pop_front();
        self.add("approval", if allow { "Allowed once" } else { "Declined" });
        Ok(())
    }

    fn handle(&mut self, event: Event) -> io::Result<()> {
        match event {
            Event::Diagnostic(line) => {
                self.transcript.record("backend_stderr", json!(line))?;
                self.add(self.agent(), &line);
                Ok(())
            }
            Event::Closed => {
                self.transcript.record("backend_closed", Value::Null)?;
                self.add("aum", &format!("{} disconnected.", self.agent()));
                self.backend = None;
                self.thread = None;
                self.finish_turn();
                Ok(())
            }
            Event::Message(message) => {
                self.transcript.record("backend_event", message.clone())?;
                if self.agent.is_acp() {
                    self.acp_message(message)
                } else {
                    self.message(message)
                }
            }
        }
    }

    fn message(&mut self, message: Value) -> io::Result<()> {
        let params = &message["params"];
        if let Some(method) = message["method"].as_str() {
            if let Some(id) = message.get("id") {
                if matches!(
                    method,
                    "item/commandExecution/requestApproval"
                        | "item/fileChange/requestApproval"
                        | "item/permissions/requestApproval"
                ) {
                    self.approvals.push_back(message);
                } else {
                    self.send(json!({"id": id, "error": {"code": -32601, "message": "Unsupported Codex server request"}}))?;
                    self.add(
                        "aum",
                        &format!("Codex requested an unsupported interaction ({method})."),
                    );
                }
                return Ok(());
            }
            match method {
                "turn/started" => {
                    self.turn = params["turn"]["id"].as_str().map(str::to_owned);
                    if std::mem::take(&mut self.interrupt_pending) {
                        self.interrupt()?;
                    }
                }
                "turn/completed" => {
                    if let Some(error) = params["turn"]["error"]["message"].as_str() {
                        self.add("codex", error);
                    }
                    self.finish_turn();
                }
                "serverRequest/resolved" => self
                    .approvals
                    .retain(|approval| approval["id"] != params["requestId"]),
                "item/started" | "item/completed" => self.item(&params["item"]),
                "item/agentMessage/delta" => {
                    let delta = params["delta"].as_str().unwrap_or_default();
                    if let Some(entry) = self.entry(&params["itemId"]) {
                        entry.text.push_str(delta);
                    }
                }
                "error" => {
                    if let Some(error) = params["error"]["message"].as_str() {
                        self.add("codex", error);
                    }
                }
                _ => {}
            }
        } else if let Some(error) = message.get("error") {
            self.add(
                "codex",
                error["message"].as_str().unwrap_or("Protocol error"),
            );
            match message["id"].as_str() {
                Some("init" | "thread") => {
                    self.backend = None;
                    self.finish_turn();
                }
                Some("turn") => self.finish_turn(),
                _ => {}
            }
        } else {
            let result = &message["result"];
            match message["id"].as_str() {
                Some("init") => {
                    self.send(json!({"method": "initialized"}))?;
                    let mut params = json!({"cwd": self.cwd, "ephemeral": true});
                    if let Some(mode) = self.approval_mode {
                        let (policy, sandbox) = match mode {
                            ApprovalMode::Auto => ("on-request", "workspace-write"),
                            ApprovalMode::Ask => ("untrusted", "read-only"),
                        };
                        params["approvalPolicy"] = json!(policy);
                        params["sandbox"] = json!(sandbox);
                    }
                    self.send(request("thread", "thread/start", params))?;
                }
                Some("thread") => {
                    self.thread = result["thread"]["id"].as_str().map(str::to_owned);
                    if self.thread.is_none() {
                        return Err(io::Error::other("Codex did not return a thread ID"));
                    }
                    self.model = result["model"].as_str().unwrap_or("default").into();
                    self.start_turn()?;
                }
                _ => {}
            }
        }
        Ok(())
    }

    fn entry(&mut self, id: &Value) -> Option<&mut Entry> {
        let id = id.as_str()?;
        self.entries
            .iter_mut()
            .find(|entry| entry.id.as_deref() == Some(id))
    }

    fn item(&mut self, item: &Value) {
        let Some(id) = item["id"].as_str() else {
            return;
        };
        let (label, text) = match item["type"].as_str() {
            Some("agentMessage") => ("codex", item["text"].as_str().unwrap_or_default().into()),
            Some("commandExecution") => (
                "tool",
                format!(
                    "{}\n{}",
                    item["command"].as_str().unwrap_or_default(),
                    item["aggregatedOutput"].as_str().unwrap_or_default()
                ),
            ),
            Some("fileChange") => ("tool", item["changes"].to_string()),
            Some(
                "mcpToolCall" | "dynamicToolCall" | "webSearch" | "imageGeneration" | "imageView",
            ) => ("tool", item.to_string()),
            _ => return,
        };
        if let Some(entry) = self.entry(&item["id"]) {
            entry.text = text;
        } else {
            self.entries.push(Entry {
                label,
                id: Some(id.into()),
                text,
                collapsed: label == "tool",
            });
        }
    }
}
