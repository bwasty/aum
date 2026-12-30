use super::Transcript;
use serde::Serialize;
use serde_json::Value;
use std::fs::{self, File};
use std::io::{self, BufRead, BufReader};
use std::path::{Component, Path};

#[derive(Serialize)]
pub struct Summary {
    id: String,
    title: String,
    agent: String,
    timestamp_ms: u64,
}

#[derive(Serialize)]
pub struct Message {
    label: String,
    text: String,
}

fn events(path: &Path) -> io::Result<impl Iterator<Item = Value>> {
    Ok(BufReader::new(File::open(path)?)
        .lines()
        .map_while(Result::ok)
        // The last line may still be getting written by another AUM process.
        .filter_map(|line| serde_json::from_str(&line).ok()))
}

fn project_events(
    path: &Path,
    cwd: &Path,
) -> io::Result<Option<(Value, impl Iterator<Item = Value>)>> {
    let mut records = events(path)?;
    Ok(records.next().and_then(|header| {
        let matches_project = header["data"]["cwd"].as_str().is_some_and(|project| {
            let project = Path::new(project);
            project == cwd || project.canonicalize().is_ok_and(|path| path == cwd)
        });
        (header["type"] == "session" && matches_project).then_some((header, records))
    }))
}

pub fn list(cwd: &Path) -> io::Result<Vec<Summary>> {
    let directory = match fs::read_dir(Transcript::directory()?) {
        Ok(directory) => directory,
        Err(error) if error.kind() == io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(error) => return Err(error),
    };
    let mut summaries = Vec::new();
    for file in directory {
        let file = file?;
        let path = file.path();
        if path.extension().and_then(|ext| ext.to_str()) != Some("jsonl")
            || !file.file_type()?.is_file()
        {
            continue;
        }
        let Ok(Some((header, records))) = project_events(&path, cwd) else {
            continue;
        };
        let mut first_local = None;
        let mut first_prompt = None;
        for event in records {
            match event["type"].as_str() {
                Some("prompt") if event["data"].is_string() => {
                    first_prompt = event["data"].as_str().map(str::to_owned);
                    break;
                }
                Some("aum") if first_local.is_none() => {
                    first_local = event["data"]["command"].as_str().map(str::to_owned);
                }
                _ => {}
            }
        }
        if let Some(title) = first_prompt.or(first_local) {
            summaries.push(Summary {
                id: file.file_name().to_string_lossy().into(),
                title: title
                    .lines()
                    .next()
                    .unwrap_or("")
                    .chars()
                    .take(120)
                    .collect(),
                agent: header["data"]["backend"].as_str().unwrap_or("aum").into(),
                timestamp_ms: header["timestamp_ms"].as_u64().unwrap_or_default(),
            });
        }
    }
    summaries.sort_by(|a, b| {
        b.timestamp_ms
            .cmp(&a.timestamp_ms)
            .then_with(|| a.id.cmp(&b.id))
    });
    Ok(summaries)
}

pub fn read(cwd: &Path, id: &str) -> io::Result<Vec<Message>> {
    let path = Path::new(id);
    if !matches!(
        path.components().collect::<Vec<_>>().as_slice(),
        [Component::Normal(_)]
    ) || path.extension().and_then(|ext| ext.to_str()) != Some("jsonl")
    {
        return Err(io::Error::other("Invalid session ID"));
    }
    let path = Transcript::directory()?.join(path);
    if !fs::symlink_metadata(&path)?.is_file() {
        return Err(io::Error::other("Invalid session file"));
    }
    let (header, records) = project_events(&path, cwd)?
        .ok_or_else(|| io::Error::other("Session is outside this project"))?;
    let agent = header["data"]["backend"].as_str().unwrap_or("grok");
    Ok(conversation(records, agent))
}

fn conversation(records: impl Iterator<Item = Value>, agent: &str) -> Vec<Message> {
    let mut messages: Vec<Message> = Vec::new();
    let mut grok_reply: Option<usize> = None;
    for event in records {
        let data = &event["data"];
        let (label, text) = match event["type"].as_str() {
            Some("prompt") => {
                grok_reply = None;
                ("you", data.as_str())
            }
            Some("aum") => {
                if let Some(command) = data["command"].as_str() {
                    messages.push(Message {
                        label: "you".into(),
                        text: command.into(),
                    });
                }
                ("aum", data["output"].as_str())
            }
            Some("backend_event") => {
                let item = &data["params"]["item"];
                let update = &data["params"]["update"];
                match data["method"].as_str() {
                    Some("item/completed") if item["type"] == "agentMessage" => {
                        ("codex", item["text"].as_str())
                    }
                    Some("session/update") if update["sessionUpdate"] == "agent_message_chunk" => {
                        if let Some(chunk) = update["content"]["text"].as_str() {
                            if let Some(index) = grok_reply {
                                messages[index].text.push_str(chunk);
                                continue;
                            }
                            grok_reply = Some(messages.len());
                        }
                        (agent, update["content"]["text"].as_str())
                    }
                    Some("session/update") if update["sessionUpdate"] == "tool_call" => {
                        grok_reply = None;
                        ("tool", update["title"].as_str())
                    }
                    Some("item/completed") if item["type"] == "commandExecution" => {
                        messages.push(Message {
                            label: "tool".into(),
                            text: format!(
                                "{}\n{}",
                                item["command"].as_str().unwrap_or("Tool call"),
                                item["aggregatedOutput"].as_str().unwrap_or("")
                            ),
                        });
                        continue;
                    }
                    _ => continue,
                }
            }
            _ => continue,
        };
        if let Some(text) = text {
            messages.push(Message {
                label: label.into(),
                text: text.into(),
            });
        }
    }
    messages
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn replays_existing_codex_and_grok_records_with_local_output() {
        let records = [
            json!({"type": "prompt", "data": "First prompt"}),
            json!({"type": "backend_event", "data": {"method": "item/completed", "params": {"item": {"type": "agentMessage", "text": "Codex reply"}}}}),
            json!({"type": "aum", "data": {"command": ";s", "output": "Status"}}),
            json!({"type": "prompt", "data": "Next prompt"}),
            json!({"type": "backend_event", "data": {"method": "session/update", "params": {"update": {"sessionUpdate": "agent_message_chunk", "content": {"text": "Grok "}}}}}),
            json!({"type": "backend_event", "data": {"method": "session/update", "params": {"update": {"sessionUpdate": "agent_message_chunk", "content": {"text": "reply"}}}}}),
        ];
        let messages = conversation(records.into_iter(), "grok");
        let visible: Vec<_> = messages
            .iter()
            .map(|message| (message.label.as_str(), message.text.as_str()))
            .collect();
        assert_eq!(
            visible,
            [
                ("you", "First prompt"),
                ("codex", "Codex reply"),
                ("you", ";s"),
                ("aum", "Status"),
                ("you", "Next prompt"),
                ("grok", "Grok reply"),
            ]
        );
    }
}
