mod workbench;

use aul::session::{history, ApprovalMode, Session};
use serde::Deserialize;
use serde_json::{json, Value};
use std::sync::Mutex;
use tauri::State;

#[derive(Default)]
pub struct AppState {
    harness: Mutex<Option<Session>>,
}

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
enum HarnessAction {
    Prompt {
        text: String,
        display: Option<String>,
    },
    Preview {
        text: String,
        output: String,
    },
    Local {
        text: String,
    },
    Approve {
        id: Value,
        answer: String,
    },
    Interrupt,
    New {
        agent: String,
        mode: ApprovalMode,
    },
    Poll,
}

fn harness_snapshot(session: &Session) -> Value {
    let entries: Vec<_> = session
        .visible_entries()
        .iter()
        .map(|entry| json!({"label": entry.label, "text": entry.text}))
        .collect();
    let approval = session
        .approval()
        .map(|(id, details)| json!({"id": id, "details": details}));
    json!({
        "id": session.id(),
        "cwd": session.cwd.to_string_lossy(),
        "mode": session.approval_mode,
        "model": session.model,
        "agent": session.agent(),
        "active": session.active,
        "approval": approval,
        "entries": entries,
    })
}

#[tauri::command]
async fn update_harness(
    action: HarnessAction,
    state: State<'_, AppState>,
) -> Result<Option<Value>, String> {
    let mut slot = state.harness.lock().map_err(|error| error.to_string())?;
    if let HarnessAction::New { agent, mode } = action {
        if slot.as_ref().is_some_and(|session| session.active) {
            return Err("Interrupt the current turn before starting a new session.".into());
        }
        let session =
            Session::open_with_mode(Some(&agent), Some(mode)).map_err(|error| error.to_string())?;
        let snapshot = harness_snapshot(&session);
        *slot = Some(session);
        return Ok(Some(snapshot));
    }
    let session = slot.as_mut().ok_or("Start a session first.")?;
    let updated = session.poll().map_err(|error| error.to_string())?;
    match action {
        HarnessAction::Prompt { text, display } => session.submit_prompt_as(text, display),
        HarnessAction::Preview { text, output } => session.record_desktop_output(&text, &output),
        HarnessAction::Local { text } => session.submit_local(&text),
        HarnessAction::Approve { id, answer } => session.approve_pending(&id, &answer),
        HarnessAction::Interrupt => session.interrupt(),
        HarnessAction::New { .. } => unreachable!("new session handled above"),
        HarnessAction::Poll if !updated => return Ok(None),
        HarnessAction::Poll => Ok(()),
    }
    .map_err(|error| error.to_string())?;
    Ok(Some(harness_snapshot(session)))
}

#[tauri::command]
fn get_trace(state: State<'_, AppState>) -> Result<Value, String> {
    let slot = state.harness.lock().map_err(|error| error.to_string())?;
    match slot.as_ref() {
        Some(session) => session.trace().map_err(|error| error.to_string()),
        None => Ok(json!({"turns": []})),
    }
}

#[tauri::command]
fn export_trace(state: State<'_, AppState>) -> Result<String, String> {
    let slot = state.harness.lock().map_err(|error| error.to_string())?;
    slot.as_ref()
        .ok_or("Start an agent turn before exporting a trace.")?
        .export_trace()
        .map(|path| path.display().to_string())
        .map_err(|error| error.to_string())
}

#[tauri::command]
async fn list_sessions() -> Result<Vec<history::Summary>, String> {
    std::env::current_dir()
        .and_then(|cwd| history::list(&cwd))
        .map_err(|error| error.to_string())
}

#[tauri::command]
async fn read_session(id: String) -> Result<Vec<history::Message>, String> {
    std::env::current_dir()
        .and_then(|cwd| history::read(&cwd, &id))
        .map_err(|error| error.to_string())
}

#[tauri::command]
fn get_tasks_preview() -> String {
    let cwd = std::env::current_dir().unwrap_or_default();
    aul::core::tasks_preview(&cwd)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(AppState::default())
        .manage(workbench::EvalSlot::default())
        .setup(|app| {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            update_harness,
            get_trace,
            export_trace,
            workbench::run_eval,
            workbench::mcp_request,
            list_sessions,
            read_session,
            get_tasks_preview,
        ])
        .run(tauri::generate_context!())
        .expect("error while building tauri application");
}
