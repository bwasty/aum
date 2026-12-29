use serde_json::{json, Value};
use std::fs::File;
use std::io::{self, BufRead, BufReader};
use std::path::Path;

pub(crate) fn read(path: &Path) -> io::Result<Value> {
    let events = BufReader::new(File::open(path)?)
        .lines()
        .map(|line| Ok(serde_json::from_str::<Value>(&line?)?));
    summarize(events)
}

fn summarize(events: impl IntoIterator<Item = io::Result<Value>>) -> io::Result<Value> {
    let mut turns: Vec<Value> = Vec::new();
    let mut session = Value::Null;
    let mut model = Value::Null;
    let mut last_usage = Value::Null;
    let mut acp_prompt_sent = false;
    for event in events {
        let event = event?;
        let data = &event["data"];
        let at = &event["timestamp_ms"];
        let kind = event["type"].as_str().unwrap_or_default();
        if kind == "session" {
            session = data.clone();
        }
        if kind == "prompt" {
            acp_prompt_sent = false;
            if let Some(previous) = turns.last_mut().filter(|turn| turn["status"] == "running") {
                finish(previous, at, "ended");
            }
            turns.push(json!({
                "id": null, "model": model, "started_ms": at, "latency_ms": null,
                "status": "running", "tokens": null, "tools": [], "approvals": [],
            }));
            continue;
        }
        let params = &data["params"];
        if kind == "backend_event" && data["method"] == "thread/tokenUsage/updated" {
            if let Some(turn) = turns
                .iter_mut()
                .rev()
                .find(|turn| turn["id"].is_string() && turn["id"] == params["turnId"])
            {
                update_usage(turn, &params["tokenUsage"], &mut last_usage);
            }
            continue;
        }
        let Some(turn) = turns.last_mut() else {
            continue;
        };
        match kind {
            "approval" => update_approval(turn, &data["id"], &data["result"]),
            "backend_closed" if turn["status"] == "running" => finish(turn, at, "disconnected"),
            "acp_prompt_sent" => acp_prompt_sent = true,
            "interrupt" if turn["id"].is_null() && !acp_prompt_sent => {
                finish(turn, at, "interrupted")
            }
            "backend_event" => {
                if data["id"] == "thread" && data["result"]["model"].is_string() {
                    model = data["result"]["model"].clone();
                    turn["model"] = model.clone();
                    last_usage = Value::Null;
                }
                match data["method"].as_str().unwrap_or_default() {
                    "turn/started" => turn["id"] = params["turn"]["id"].clone(),
                    "turn/completed" => finish(
                        turn,
                        at,
                        params["turn"]["status"].as_str().unwrap_or("completed"),
                    ),
                    "item/started" | "item/completed" => update_tool(turn, &params["item"]),
                    method @ ("item/commandExecution/requestApproval"
                    | "item/fileChange/requestApproval"
                    | "item/permissions/requestApproval"
                    | "session/request_permission") => {
                        turn["approvals"].as_array_mut().unwrap().push(json!({
                            "id": data["id"], "kind": method, "decision": null,
                        }));
                    }
                    "session/update" => {
                        let update = &params["update"];
                        if matches!(
                            update["sessionUpdate"].as_str(),
                            Some("tool_call" | "tool_call_update")
                        ) {
                            update_acp_tool(turn, update);
                        }
                    }
                    _ if data["id"] == "turn" && data["result"]["stopReason"].is_string() => {
                        let status = match data["result"]["stopReason"].as_str().unwrap() {
                            "end_turn" => "completed",
                            "cancelled" => "interrupted",
                            reason => reason,
                        };
                        finish(turn, at, status);
                    }
                    _ if data.get("error").is_some()
                        && matches!(
                            data["id"].as_str(),
                            Some("init" | "auth" | "thread" | "turn")
                        ) =>
                    {
                        finish(turn, at, "failed");
                    }
                    _ => {}
                }
            }
            _ => {}
        }
    }
    Ok(json!({"session": session, "turns": turns}))
}

fn finish(turn: &mut Value, at: &Value, status: &str) {
    turn["latency_ms"] = json!(at
        .as_u64()
        .unwrap_or_default()
        .saturating_sub(turn["started_ms"].as_u64().unwrap_or_default()));
    turn["status"] = json!(status);
}

fn update_usage(turn: &mut Value, usage: &Value, last_usage: &mut Value) {
    let total = &usage["total"];
    if !total.is_object() {
        turn["tokens"] = usage["last"].clone();
        return;
    }
    for field in [
        "inputTokens",
        "cachedInputTokens",
        "outputTokens",
        "reasoningOutputTokens",
        "totalTokens",
    ] {
        if let Some(reported) = total[field].as_u64() {
            let previous = last_usage[field].as_u64().unwrap_or_default();
            let accumulated = turn["tokens"][field].as_u64().unwrap_or_default();
            let delta = reported.saturating_sub(previous);
            turn["tokens"][field] = json!(accumulated.saturating_add(delta));
        }
    }
    *last_usage = total.clone();
}

fn update_approval(turn: &mut Value, id: &Value, result: &Value) {
    let approvals = turn["approvals"].as_array_mut().unwrap();
    if let Some(request) = approvals.iter_mut().find(|request| request["id"] == *id) {
        request["decision"] = if let Some(permissions) = result["permissions"].as_object() {
            json!(if permissions.is_empty() {
                "decline"
            } else {
                "accept"
            })
        } else if let Some(outcome) = result["outcome"]["outcome"].as_str() {
            if outcome == "selected" {
                result["outcome"]["optionId"].clone()
            } else {
                json!(outcome)
            }
        } else {
            result["decision"].clone()
        };
    }
}

fn update_acp_tool(turn: &mut Value, update: &Value) {
    let Some(id) = update["toolCallId"].as_str() else {
        return;
    };
    let tools = turn["tools"].as_array_mut().unwrap();
    let tool = match tools.iter_mut().find(|tool| tool["id"] == id) {
        Some(tool) => tool,
        None => {
            tools.push(json!({"id": id, "kind": "tool", "label": null, "status": null}));
            tools.last_mut().unwrap()
        }
    };
    for (field, key) in [("kind", "kind"), ("label", "title"), ("status", "status")] {
        if let Some(value) = update[key].as_str() {
            tool[field] = json!(value);
        }
    }
}

fn update_tool(turn: &mut Value, item: &Value) {
    let kind = item["type"].as_str().unwrap_or_default();
    if !matches!(
        kind,
        "commandExecution"
            | "fileChange"
            | "mcpToolCall"
            | "dynamicToolCall"
            | "webSearch"
            | "imageGeneration"
            | "imageView"
    ) || !item["id"].is_string()
    {
        return;
    }
    let tools = turn["tools"].as_array_mut().unwrap();
    let tool = json!({
        "id": item["id"], "kind": kind,
        "label": item["command"].as_str().or_else(|| item["tool"].as_str()),
        "status": item["status"],
    });
    if let Some(existing) = tools.iter_mut().find(|tool| tool["id"] == item["id"]) {
        *existing = tool;
    } else {
        tools.push(tool);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn summarizes_completed_and_pending_turns_from_the_shared_transcript() {
        let events = [
            ("prompt", json!("first")),
            (
                "backend_event",
                json!({"method":"turn/started","params":{"turn":{"id":"a"}}}),
            ),
            (
                "backend_event",
                json!({"method":"item/started","params":{"item":{"id":"cmd","type":"commandExecution","command":"pwd"}}}),
            ),
            (
                "backend_event",
                json!({"method":"item/commandExecution/requestApproval","id":4}),
            ),
            ("approval", json!({"id":4,"result":{"decision":"accept"}})),
            (
                "backend_event",
                json!({"method":"item/completed","params":{"item":{"id":"cmd","type":"commandExecution","command":"pwd","status":"completed"}}}),
            ),
            (
                "backend_event",
                json!({"method":"thread/tokenUsage/updated","params":{"turnId":"a","tokenUsage":{"total":{"totalTokens":42}}}}),
            ),
            (
                "backend_event",
                json!({"method":"turn/completed","params":{"turn":{"id":"a","status":"completed"}}}),
            ),
            ("prompt", json!("second")),
            (
                "backend_event",
                json!({"method":"turn/started","params":{"turn":{"id":"b"}}}),
            ),
            (
                "backend_event",
                json!({"method":"thread/tokenUsage/updated","params":{"turnId":"b","tokenUsage":{"total":{"totalTokens":52}}}}),
            ),
            (
                "backend_event",
                json!({"method":"thread/tokenUsage/updated","params":{"turnId":"b","tokenUsage":{"total":{"totalTokens":56}}}}),
            ),
        ];
        let trace = summarize(events.into_iter().enumerate().map(|(i, (kind, data))| {
            Ok(json!({"timestamp_ms": i * 10, "type": kind, "data": data}))
        }))
        .unwrap();
        let first = &trace["turns"][0];
        assert_eq!(first["latency_ms"], 70);
        assert_eq!(first["tools"].as_array().unwrap().len(), 1);
        assert_eq!(first["tools"][0]["status"], "completed");
        assert_eq!(first["approvals"][0]["decision"], "accept");
        assert_eq!(first["tokens"]["totalTokens"], 42);
        assert_eq!(trace["turns"][1]["status"], "running");
        assert_eq!(trace["turns"][1]["tokens"]["totalTokens"], 14);
    }
}
