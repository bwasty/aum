use crate::session::Session;
use serde_json::{json, Value};
use std::io;
use std::time::{Duration, Instant};
use tao::dpi::LogicalSize;
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::platform::run_return::EventLoopExtRunReturn;
use tao::window::WindowBuilder;
use wry::{NewWindowResponse, WebViewBuilder};

enum Action {
    Ready,
    Prompt(String),
    Approve(Value, String),
    Fold(usize),
    Interrupt,
}

impl Action {
    fn parse(body: &str) -> Option<Self> {
        let data: Value = serde_json::from_str(body).ok()?;
        Some(match data["action"].as_str()? {
            "ready" => Self::Ready,
            "prompt" => Self::Prompt(data["text"].as_str()?.trim().to_owned()),
            "approve" => Self::Approve(data.get("id")?.clone(), data["answer"].as_str()?.into()),
            "fold" => Self::Fold(data["index"].as_u64()?.try_into().ok()?),
            "interrupt" => Self::Interrupt,
            _ => return None,
        })
    }

    fn apply(self, session: &mut Session) -> io::Result<()> {
        match self {
            Self::Prompt(text) if session.approval_id().is_none() => session.submit(text)?,
            Self::Approve(id, answer) if session.approval_id() == Some(&id) => {
                session.submit(answer)?;
            }
            Self::Fold(index) => {
                if let Some(entry) = session
                    .entries
                    .get_mut(index)
                    .filter(|entry| entry.label == "tool")
                {
                    entry.collapsed = !entry.collapsed;
                }
            }
            Self::Interrupt if session.active => session.interrupt()?,
            _ => {}
        }
        Ok(())
    }
}

fn snapshot(session: &Session) -> Value {
    let entries: Vec<_> = session
        .entries
        .iter()
        .map(|entry| {
            let text = if entry.collapsed {
                entry.text.lines().next().unwrap_or_default()
            } else {
                &entry.text
            };
            json!({"label": entry.label, "text": text, "collapsed": entry.collapsed})
        })
        .collect();
    let approval = session
        .approval()
        .map(|(id, details)| json!({"id": id, "details": details}));
    json!({
        "cwd": session.cwd.to_string_lossy(),
        "model": session.model,
        "active": session.active,
        "tasks": session.tasks,
        "approval": approval,
        "entries": entries,
    })
}

pub fn run() -> Result<(), Box<dyn std::error::Error>> {
    let mut session = Session::open(None)?;
    let mut event_loop = EventLoopBuilder::<Action>::with_user_event().build();
    let window = WindowBuilder::new()
        .with_title("AUM")
        .with_inner_size(LogicalSize::new(1080, 720))
        .with_min_inner_size(LogicalSize::new(550, 420))
        .build(&event_loop)?;
    let proxy = event_loop.create_proxy();
    let webview = WebViewBuilder::new()
        .with_html(include_str!("ui.html"))
        .with_navigation_handler(|url| url == "about:blank")
        .with_new_window_req_handler(|_, _| NewWindowResponse::Deny)
        .with_ipc_handler(move |message| {
            if let Some(action) = Action::parse(message.body()) {
                let _ = proxy.send_event(action);
            }
        })
        .build(&window)?;
    let mut ready = false;
    let mut last = String::new();
    let mut render_at = Instant::now();
    let mut result = Ok(());
    event_loop.run_return(|event, _, flow| {
        let update = match event {
            Event::WindowEvent {
                event: WindowEvent::CloseRequested,
                ..
            } => {
                *flow = ControlFlow::Exit;
                return;
            }
            Event::UserEvent(action) => {
                if matches!(action, Action::Ready) {
                    ready = true;
                    last.clear();
                }
                action.apply(&mut session)
            }
            Event::MainEventsCleared if Instant::now() >= render_at => session.poll(),
            _ => return,
        };
        result = update.and_then(|()| {
            render_at =
                Instant::now() + Duration::from_millis(if session.active { 50 } else { 350 });
            *flow = ControlFlow::WaitUntil(render_at);
            if ready {
                let next = snapshot(&session).to_string();
                if next != last {
                    webview
                        .evaluate_script(&format!("window.renderSession({next})"))
                        .map_err(io::Error::other)?;
                    last = next;
                }
            }
            Ok(())
        });
        if result.is_err() {
            *flow = ControlFlow::Exit;
        }
    });
    result?;
    Ok(())
}
