use crate::backend::{request, Backend, Codex, Event};
use crossterm::event::{self, Event as TerminalEvent, KeyCode, KeyEventKind, KeyModifiers};
use ratatui::layout::{Constraint, Direction, Layout};
use ratatui::style::{Color, Style};
use ratatui::text::Text;
use ratatui::widgets::{Block, Borders, Paragraph, Wrap};
use serde_json::{json, Value};
use std::collections::VecDeque;
use std::fs::{self, File, OpenOptions};
use std::io::{self, IsTerminal, Write};
use std::path::PathBuf;
use std::process::Command;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use unicode_segmentation::UnicodeSegmentation;
use unicode_width::UnicodeWidthStr;

fn now() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis()
}

struct Transcript(File);

impl Transcript {
    fn open() -> io::Result<Self> {
        let state = std::env::var_os("XDG_STATE_HOME")
            .filter(|value| !value.is_empty())
            .map(PathBuf::from)
            .or_else(|| std::env::home_dir().map(|home| home.join(".local/state")))
            .ok_or_else(|| io::Error::other("Set XDG_STATE_HOME to store AUM sessions"))?;
        let directory = state.join("aum/sessions");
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
        Ok(Self(options.open(path)?))
    }

    fn record(&mut self, kind: &str, data: Value) -> io::Result<()> {
        serde_json::to_writer(
            &mut self.0,
            &json!({"timestamp_ms": now(), "type": kind, "data": data}),
        )?;
        self.0.write_all(b"\n")
    }
}

struct Entry {
    label: &'static str,
    id: Option<String>,
    text: String,
    collapsed: bool,
}

struct Session {
    cwd: PathBuf,
    backend: Option<Box<dyn Backend>>,
    transcript: Transcript,
    entries: Vec<Entry>,
    visible_from: usize,
    approvals: VecDeque<Value>,
    thread: Option<String>,
    turn: Option<String>,
    pending: Option<String>,
    active: bool,
    interrupt_pending: bool,
    model: String,
    tasks: String,
    input: String,
    scroll_from_bottom: u16,
}

impl Session {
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
        self.tasks = aul::core::tasks_preview(&self.cwd);
    }

    fn submit(&mut self, line: String) -> io::Result<()> {
        if line.is_empty() {
            return Ok(());
        }
        if line == "clear" {
            self.visible_from = self.entries.len();
            self.scroll_from_bottom = 0;
            return self.transcript.record("clear", Value::Null);
        }
        if !self.approvals.is_empty() {
            return self.approve(&line);
        }
        self.scroll_from_bottom = 0;
        if let Some(output) = aul::core::dispatch_local(&line) {
            self.transcript
                .record("aum", json!({"command": line, "output": output}))?;
            self.add("aum", &output);
            self.refresh_tasks();
        } else if self.active {
            self.add("aum", "A turn is running. Ctrl-C interrupts it.");
        } else {
            self.transcript.record("prompt", json!(line))?;
            self.add("you", &line);
            self.pending = Some(line);
            self.active = true;
            if self.thread.is_some() {
                self.start_turn()?;
            } else {
                match Codex::spawn() {
                    Ok(backend) => self.backend = Some(Box::new(backend)),
                    Err(error) => {
                        self.add("aum", &format!("Could not start Codex: {error}"));
                        self.finish_turn();
                        return Ok(());
                    }
                }
                self.send(request(
                    "init",
                    "initialize",
                    json!({
                        "clientInfo": {"name": "aum", "version": env!("CARGO_PKG_VERSION")}
                    }),
                ))?;
            }
        }
        Ok(())
    }

    fn start_turn(&mut self) -> io::Result<()> {
        if let Some(prompt) = self.pending.take() {
            let params =
                json!({"threadId": self.thread, "input": [{"type": "text", "text": prompt}]});
            self.send(request("turn", "turn/start", params))?;
        }
        Ok(())
    }

    fn finish_turn(&mut self) {
        self.active = false;
        self.interrupt_pending = false;
        self.pending = None;
        self.turn = None;
        self.approvals.clear();
        self.refresh_tasks();
    }

    fn interrupt(&mut self) -> io::Result<()> {
        if self.turn.is_some() {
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
        } else {
            self.input.clear();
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
        let params = &approval["params"];
        let result = if approval["method"] == "item/permissions/requestApproval" {
            let permissions = if allow {
                params["permissions"].clone()
            } else {
                json!({})
            };
            json!({"permissions": permissions, "scope": "turn"})
        } else {
            let decision = if allow { "accept" } else { "decline" };
            if let Some(choices) = params["availableDecisions"].as_array() {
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
                self.add("codex", &line);
                Ok(())
            }
            Event::Closed => {
                self.transcript.record("backend_closed", Value::Null)?;
                self.add("aum", "Codex disconnected.");
                self.backend = None;
                self.thread = None;
                self.finish_turn();
                Ok(())
            }
            Event::Message(message) => {
                self.transcript.record("backend_event", message.clone())?;
                self.message(message)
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
                    self.scroll_from_bottom = 0;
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
                    let params = json!({"cwd": self.cwd, "ephemeral": true});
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

fn display(text: &str) -> String {
    text.chars()
        .filter(|c| !c.is_control() || matches!(c, '\n' | '\t'))
        .collect()
}

fn draw(frame: &mut ratatui::Frame, session: &Session) {
    let area = frame.area();
    let outer = Layout::vertical([
        Constraint::Min(1),
        Constraint::Length(3),
        Constraint::Length(1),
    ])
    .split(area);
    let panes = Layout::default()
        .direction(Direction::Horizontal)
        .constraints([Constraint::Percentage(70), Constraint::Percentage(30)])
        .split(outer[0]);
    let mut conversation = String::new();
    for entry in &session.entries[session.visible_from..] {
        let text = if entry.collapsed {
            entry.text.lines().next().unwrap_or_default()
        } else {
            &entry.text
        };
        let marker = if entry.collapsed { " [+]" } else { "" };
        conversation.push_str(&format!("{}{marker}  {}\n\n", entry.label, display(text)));
    }
    let input_title = if let Some(approval) = session.approvals.front() {
        let params = &approval["params"];
        let mut details = params.to_string();
        if let Some(item) = session
            .entries
            .iter()
            .find(|entry| entry.id.as_deref().is_some_and(|id| params["itemId"] == id))
        {
            details.push('\n');
            details.push_str(&item.text);
        }
        conversation.push_str(&format!("Codex approval\n{}\n", display(&details)));
        "Approval · y / n / ."
    } else if session.active {
        "Running · Ctrl-C interrupts"
    } else {
        "Prompt · Enter sends"
    };
    let conversation = Paragraph::new(Text::raw(conversation)).wrap(Wrap { trim: false });
    let content_width = panes[0].width.saturating_sub(2);
    let max_scroll = conversation
        .line_count(content_width)
        .saturating_sub(panes[0].height.saturating_sub(2) as usize);
    let offset = u16::try_from(max_scroll)
        .unwrap_or(u16::MAX)
        .saturating_sub(session.scroll_from_bottom);
    frame.render_widget(
        conversation
            .scroll((offset, 0))
            .block(Block::default().title("Conversation").borders(Borders::ALL)),
        panes[0],
    );
    frame.render_widget(
        Paragraph::new(display(&session.tasks))
            .wrap(Wrap { trim: false })
            .block(Block::default().title("Tasks").borders(Borders::ALL)),
        panes[1],
    );
    let prompt = Block::default().title(input_title).borders(Borders::ALL);
    let input_area = prompt.inner(outer[1]);
    frame.render_widget(prompt, outer[1]);
    if !input_area.is_empty() {
        let input = display(&session.input);
        let mut start = input.len();
        let mut width = 0;
        // Leave one cell for the caret when the input fills the prompt.
        let available = usize::from(input_area.width - 1);
        for (index, grapheme) in input.grapheme_indices(true).rev() {
            let next_width = width + grapheme.width();
            if next_width > available {
                break;
            }
            start = index;
            width = next_width;
        }
        frame.render_widget(Paragraph::new(&input[start..]), input_area);
        frame.set_cursor_position((input_area.x + width as u16, input_area.y));
    }
    frame.render_widget(
        Paragraph::new(format!(
            "{} · codex · {}   |   PgUp/PgDn scroll · F2 tools · q quit",
            display(&session.cwd.display().to_string()),
            display(&session.model)
        ))
        .style(Style::default().fg(Color::Cyan)),
        outer[2],
    );
}

pub fn run(agent: Option<&str>) -> io::Result<()> {
    if !io::stdin().is_terminal() || !io::stdout().is_terminal() {
        return Err(io::Error::other("the harness requires a terminal"));
    }
    let configured = std::env::var("AUM_AGENT").ok();
    let agent = agent
        .or(configured.as_deref())
        .filter(|name| !name.is_empty())
        .unwrap_or("codex");
    if agent != "codex" {
        return Err(io::Error::other(format!(
            "unknown harness backend {agent:?}; use codex"
        )));
    }
    let cwd = std::env::current_dir()?;
    let mut transcript = Transcript::open()?;
    transcript.record("session", json!({"cwd": cwd, "backend": "codex"}))?;
    let mut session = Session {
        cwd,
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
        input: String::new(),
        scroll_from_bottom: 0,
    };
    session.refresh_tasks();
    let mut terminal = ratatui::try_init()?;
    let result = event_loop(&mut terminal, &mut session);
    ratatui::restore();
    result
}

fn event_loop(terminal: &mut ratatui::DefaultTerminal, session: &mut Session) -> io::Result<()> {
    let mut last_tasks_refresh = Instant::now();
    loop {
        if last_tasks_refresh.elapsed() >= Duration::from_secs(2) {
            session.refresh_tasks();
            last_tasks_refresh = Instant::now();
        }
        for _ in 0..128 {
            let event = session
                .backend
                .as_ref()
                .and_then(|backend| backend.events().try_recv().ok());
            let Some(event) = event else { break };
            session.handle(event)?;
        }
        terminal.draw(|frame| draw(frame, session))?;
        if !event::poll(Duration::from_millis(75))? {
            continue;
        }
        match event::read()? {
            TerminalEvent::Key(key) if key.kind != KeyEventKind::Release => match key.code {
                KeyCode::Char('c') if key.modifiers.contains(KeyModifiers::CONTROL) => {
                    session.interrupt()?
                }
                KeyCode::Char('d')
                    if key.modifiers.contains(KeyModifiers::CONTROL)
                        && session.input.is_empty() =>
                {
                    return Ok(())
                }
                KeyCode::Enter => {
                    let input = std::mem::take(&mut session.input);
                    let input = input.trim();
                    if matches!(input, "q" | "exit") {
                        return Ok(());
                    }
                    session.submit(input.to_owned())?;
                }
                KeyCode::Char(c)
                    if !key
                        .modifiers
                        .intersects(KeyModifiers::CONTROL | KeyModifiers::ALT) =>
                {
                    session.input.push(c)
                }
                KeyCode::Backspace => {
                    session.input.pop();
                }
                KeyCode::PageUp => {
                    session.scroll_from_bottom = session.scroll_from_bottom.saturating_add(12)
                }
                KeyCode::PageDown => {
                    session.scroll_from_bottom = session.scroll_from_bottom.saturating_sub(12)
                }
                KeyCode::F(2) => {
                    let visible = &mut session.entries[session.visible_from..];
                    let expand = visible
                        .iter()
                        .any(|entry| entry.label == "tool" && entry.collapsed);
                    for entry in visible.iter_mut().filter(|entry| entry.label == "tool") {
                        entry.collapsed = !expand;
                    }
                }
                _ => {}
            },
            _ => {}
        }
    }
}
