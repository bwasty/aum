mod workbench;

use aul::session::Session;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::sync::Mutex;
use tauri::State;

#[derive(Debug, Serialize, Deserialize, Clone)]
pub struct AumResult {
    pub code: String,
    pub text: String,
    pub suggestion: Option<String>,
}

#[derive(Debug, Serialize, Deserialize, Clone)]
pub struct HistoryEntry {
    pub input: String,
    pub output: AumResult,
}

#[derive(Default)]
pub struct AppState {
    history: Mutex<Vec<HistoryEntry>>,
    harness: Mutex<Option<Session>>,
}

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
enum HarnessAction {
    Prompt { text: String, agent: String },
    Approve { id: Value, answer: String },
    Interrupt,
    Select { agent: String },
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
        "cwd": session.cwd.to_string_lossy(),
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
    if let HarnessAction::Select { agent } = &action {
        match slot.as_ref() {
            Some(session) if session.agent() == agent => {
                return Ok(Some(harness_snapshot(session)))
            }
            Some(session) if session.active => {
                return Err("Interrupt the current turn before switching agents.".into())
            }
            _ => {}
        }
        let session = Session::open(Some(agent)).map_err(|error| error.to_string())?;
        let snapshot = harness_snapshot(&session);
        *slot = Some(session);
        return Ok(Some(snapshot));
    }
    if slot.is_none() {
        if let HarnessAction::Prompt { agent, .. } = &action {
            *slot = Some(Session::open(Some(agent)).map_err(|error| error.to_string())?);
        }
    }
    let Some(session) = slot.as_mut() else {
        return Ok(Some(json!({
            "agent": Session::default_agent(),
            "cwd": std::env::current_dir().map_err(|error| error.to_string())?.to_string_lossy(),
            "model": "default", "active": false, "approval": null, "entries": [],
        })));
    };
    let updated = session.poll().map_err(|error| error.to_string())?;
    match action {
        HarnessAction::Prompt { text, .. } => session.submit_prompt(text),
        HarnessAction::Approve { id, answer } => session.approve_pending(&id, &answer),
        HarnessAction::Interrupt => session.interrupt(),
        HarnessAction::Select { .. } => unreachable!("agent selection handled above"),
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

fn parse_result(output: &str) -> AumResult {
    let code = if output.starts_with("OK") {
        "OK"
    } else if output.starts_with("PARTIAL") {
        "PARTIAL"
    } else if output.starts_with("FAIL") {
        "FAIL"
    } else {
        "OK"
    };

    let suggestion = if output.contains(" · MORE)") {
        Some("MORE".to_string())
    } else if let Some((_, rest)) = output.rsplit_once("did you mean ") {
        Some(rest.trim_end_matches('?').to_string())
    } else if output.contains("⏎ ") {
        output
            .lines()
            .find_map(|l| l.strip_prefix("⏎ "))
            .map(|s| s.to_string())
    } else {
        None
    };

    AumResult {
        code: code.to_string(),
        text: output.to_string(),
        suggestion,
    }
}

#[tauri::command]
fn execute_command(line: String, state: State<'_, AppState>) -> Result<AumResult, String> {
    let trimmed = line.trim();
    if trimmed.is_empty() {
        return Ok(AumResult {
            code: "PARTIAL".to_string(),
            text: "PARTIAL · aum · empty line".to_string(),
            suggestion: None,
        });
    }

    let output = aul::core::dispatch_local(trimmed)
        .unwrap_or_else(|| "PARTIAL · aum · use the Agent pane to send a prompt".into());
    let result = parse_result(&output);

    let mut history = state.history.lock().map_err(|e| e.to_string())?;
    history.push(HistoryEntry {
        input: trimmed.to_string(),
        output: result.clone(),
    });

    Ok(result)
}

#[tauri::command]
fn get_completions(prefix: String) -> Vec<String> {
    let (_, completions) = aul::core::completions(&prefix);
    completions
}

#[tauri::command]
fn get_history(state: State<'_, AppState>) -> Result<Vec<HistoryEntry>, String> {
    let history = state.history.lock().map_err(|e| e.to_string())?;
    Ok(history.clone())
}

#[tauri::command]
fn clear_history(state: State<'_, AppState>) -> Result<(), String> {
    let mut history = state.history.lock().map_err(|e| e.to_string())?;
    history.clear();
    Ok(())
}

#[tauri::command]
fn get_tasks_preview() -> String {
    let cwd = std::env::current_dir().unwrap_or_default();
    aul::core::tasks_preview(&cwd)
}

#[tauri::command]
fn get_hud() -> String {
    aul::core::hud()
}

#[tauri::command]
fn get_known_words() -> Vec<String> {
    let (_, words) = aul::core::completions("");
    words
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
            execute_command,
            get_completions,
            get_history,
            clear_history,
            get_tasks_preview,
            get_hud,
            get_known_words,
        ])
        .run(tauri::generate_context!())
        .expect("error while building tauri application");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_result_ok() {
        let output = "OK · version · aum skill 1.5.0";
        let result = parse_result(output);
        assert_eq!(result.code, "OK");
        assert!(result.text.contains("version"));
    }

    #[test]
    fn test_parse_result_fail() {
        let output = "FAIL · unknown · not found";
        let result = parse_result(output);
        assert_eq!(result.code, "FAIL");
    }

    #[test]
    fn test_parse_result_partial() {
        let output = "PARTIAL · def test · no hits";
        let result = parse_result(output);
        assert_eq!(result.code, "PARTIAL");
    }

    #[test]
    fn test_parse_result_with_more_suggestion() {
        let output = "OK · TASKS\n… (+5 lines · MORE)";
        let result = parse_result(output);
        assert_eq!(result.suggestion, Some("MORE".to_string()));
    }

    #[test]
    fn test_parse_result_with_enter_suggestion() {
        let output = "OK · define TEST · private +1 · 1 shareable\n⏎ pr TEST";
        let result = parse_result(output);
        assert_eq!(result.suggestion, Some("pr TEST".to_string()));
    }

    #[test]
    fn test_get_completions() {
        let completions = get_completions("sum".to_string());
        assert!(completions.contains(&"summary".to_string()));
    }

    #[test]
    fn test_get_known_words() {
        let words = get_known_words();
        assert!(words.contains(&"summary".to_string()));
        assert!(words.contains(&"VERSION".to_string()));
    }
}
