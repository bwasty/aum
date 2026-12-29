use serde::Deserialize;
use serde_json::Value;
use std::path::PathBuf;
use std::process::Command;
use std::sync::Mutex;

#[derive(Default)]
pub struct EvalSlot(Mutex<()>);

#[derive(Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum EvalProvider {
    ClaudeCli,
    CodexCli,
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum McpAction {
    List,
    Status,
}

fn node(package: &str) -> Result<Command, String> {
    let root = std::env::var_os("AUM_WORKBENCH_ROOT")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../.."));
    if !root.is_absolute() {
        return Err("AUM_WORKBENCH_ROOT must be an absolute path.".into());
    }
    let package_dir = root.join(package);
    if !package_dir.join("node_modules").is_dir() {
        return Err(format!(
            "Install the {package} dependencies in {}.",
            package_dir.display()
        ));
    }
    let mut command = Command::new("node");
    command.current_dir(package_dir);
    Ok(command)
}

fn json_output(mut command: Command) -> Result<Value, String> {
    let output = command
        .output()
        .map_err(|error| format!("Could not start Node.js: {error}"))?;
    if !output.status.success() {
        let detail = String::from_utf8_lossy(&output.stderr);
        return Err(if detail.trim().is_empty() {
            format!("Node.js exited with {}.", output.status)
        } else {
            detail.trim().chars().take(1200).collect()
        });
    }
    serde_json::from_slice(&output.stdout)
        .map_err(|error| format!("Could not read the workbench result: {error}"))
}

#[tauri::command]
pub async fn run_eval(
    provider: EvalProvider,
    pattern: String,
    app: tauri::AppHandle,
) -> Result<Value, String> {
    use tauri::Manager;
    tauri::async_runtime::spawn_blocking(move || {
        let slot = app.state::<EvalSlot>();
        let _guard = slot
            .0
            .try_lock()
            .map_err(|_| "An evaluation is already running.")?;
        let provider = match provider {
            EvalProvider::ClaudeCli => "claude-cli",
            EvalProvider::CodexCli => "codex-cli",
        };
        let mut command = node("evals")?;
        command
            .args(["--import", "tsx", "src/desk.ts", provider, &pattern])
            .env_remove("ANTHROPIC_API_KEY")
            .env_remove("ANTHROPIC_AUTH_TOKEN")
            .env_remove("OPENAI_API_KEY");
        json_output(command)
    })
    .await
    .map_err(|error| error.to_string())?
}

#[tauri::command]
pub async fn mcp_request(action: McpAction) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let operation = match action {
            McpAction::List => "list",
            McpAction::Status => "status",
        };
        let project = std::env::current_dir().map_err(|error| error.to_string())?;
        let mut command = node("mcp")?;
        command.args(["desk.mjs", operation]).arg(project);
        json_output(command)
    })
    .await
    .map_err(|error| error.to_string())?
}
