//! ACP v1 handling shared by the terminal and Workbench.
use super::{io, json, ApprovalMode, Entry, Session, Value};

/// OpenClaw's workspace inside its Docker image; the fallback when the Gateway can't see the local folder.
const CLAW_DOCKER_CWD: &str = "/home/node/.openclaw/workspace";

fn request(id: &str, method: &str, params: Value) -> Value {
    json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params})
}

pub(super) fn permission_details(params: &Value) -> String {
    let tool = &params["toolCall"];
    let title = tool["title"].as_str().unwrap_or("Tool call");
    format!(
        "{title}\n{}",
        serde_json::to_string_pretty(tool).unwrap_or_default()
    )
}

fn permission_outcome(params: &Value, kind: &str) -> Option<Value> {
    let option = params["options"]
        .as_array()?
        .iter()
        .find(|option| option["kind"] == kind && option["optionId"].is_string())?;
    Some(json!({"outcome": "selected", "optionId": option["optionId"]}))
}

fn approval_mode_id(modes: &Value, mode: ApprovalMode) -> Option<&str> {
    let advertised = modes["availableModes"].as_array()?;
    let ids: &[&str] = match mode {
        ApprovalMode::Auto => &["auto", "default"],
        ApprovalMode::Ask => &["ask"],
    };
    ids.iter().find_map(|id| {
        advertised
            .iter()
            .find_map(|mode| mode["id"].as_str().filter(|advertised| advertised == id))
    })
}

impl Session {
    pub(super) fn acp_initialize(&mut self) -> io::Result<()> {
        self.send(request(
            "init",
            "initialize",
            json!({
                "protocolVersion": 1,
                "clientCapabilities": {},
                "clientInfo": {"name": "aum", "version": env!("CARGO_PKG_VERSION")},
            }),
        ))
    }

    fn acp_new_session(&mut self) -> io::Result<()> {
        self.send(request(
            "thread",
            "session/new",
            json!({
                "cwd": self.agent.acp_cwd(&self.cwd),
                "mcpServers": [],
            }),
        ))
    }

    pub(super) fn acp_start_turn(&mut self) -> io::Result<()> {
        if let Some(prompt) = self.pending.take() {
            self.send(request(
                "turn",
                "session/prompt",
                json!({
                    "sessionId": self.thread,
                    "prompt": [{"type": "text", "text": prompt}],
                }),
            ))?;
            self.transcript.record("acp_prompt_sent", Value::Null)?;
        }
        Ok(())
    }

    pub(super) fn acp_interrupt(&mut self) -> io::Result<()> {
        if self.interrupt_pending {
            return Ok(());
        }
        self.send(json!({
            "jsonrpc": "2.0",
            "method": "session/cancel",
            "params": {"sessionId": self.thread},
        }))?;
        self.interrupt_pending = true;
        while let Some(approval) = self.approvals.front() {
            self.acp_reply(approval["id"].clone(), json!({"outcome": "cancelled"}))?;
            self.approvals.pop_front();
        }
        self.add("aum", "Interrupt requested.");
        Ok(())
    }

    fn acp_reply(&mut self, id: Value, outcome: Value) -> io::Result<()> {
        let reply = json!({"jsonrpc": "2.0", "id": id, "result": {"outcome": outcome}});
        self.send(reply.clone())?;
        self.transcript.record("approval", reply)
    }

    pub(super) fn acp_approve(&mut self, allow: bool) -> io::Result<()> {
        let Some(approval) = self.approvals.front() else {
            return Ok(());
        };
        let kind = if allow { "allow_once" } else { "reject_once" };
        let outcome = match permission_outcome(&approval["params"], kind) {
            Some(outcome) => outcome,
            None if !allow => json!({"outcome": "cancelled"}),
            None => {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidInput,
                    "Grok did not offer a one-time approval. Decline or interrupt the turn.",
                ))
            }
        };
        self.acp_reply(approval["id"].clone(), outcome)?;
        self.approvals.pop_front();
        self.add("approval", if allow { "Allowed once" } else { "Declined" });
        Ok(())
    }

    pub(super) fn acp_message(&mut self, message: Value) -> io::Result<()> {
        let params = &message["params"];
        if let Some(method) = message["method"].as_str() {
            let current_session = params["sessionId"]
                .as_str()
                .zip(self.thread.as_deref())
                .is_some_and(|(received, current)| received == current);
            if let Some(id) = message.get("id") {
                if method != "session/request_permission" {
                    return self.send(json!({
                        "jsonrpc": "2.0", "id": id,
                        "error": {"code": -32601, "message": "Unsupported ACP client method"},
                    }));
                }
                if !current_session || !self.active || self.interrupt_pending {
                    return self.acp_reply(id.clone(), json!({"outcome": "cancelled"}));
                }
                self.approvals.push_back(message);
            } else if method == "session/update" && current_session && self.active {
                self.acp_update(&params["update"]);
            } else if method == "$/cancel_request"
                && (params["requestId"].is_number() || params["requestId"].is_string())
            {
                let id = &params["requestId"];
                if self.approvals.iter().any(|approval| approval["id"] == *id) {
                    self.acp_reply(id.clone(), json!({"outcome": "cancelled"}))?;
                    self.approvals.retain(|approval| approval["id"] != *id);
                }
            }
            return Ok(());
        }

        let id = message["id"].as_str().unwrap_or_default();
        if let Some(error) = message.get("error") {
            let mut description = error["message"]
                .as_str()
                .unwrap_or("ACP protocol error")
                .to_string();
            if let Some(details) = error["data"]["details"].as_str() {
                description = format!("{description}: {details}");
            }
            if description.contains("cwd is unavailable") {
                // OpenClaw checks the folder on the Gateway host. In the usual Docker setup that host
                // can't see this machine's paths: retry once with the container's workspace.
                let unset = std::env::var("AUM_CLAW_CWD").map_or(true, |v| v.is_empty());
                if id == "thread" && self.agent == super::Agent::Claw && unset {
                    std::env::set_var("AUM_CLAW_CWD", CLAW_DOCKER_CWD);
                    self.add(
                        "aum",
                        &format!("The Gateway can't see this folder; using its workspace {CLAW_DOCKER_CWD} (AUM_CLAW_CWD chooses another)."),
                    );
                    return self.acp_new_session();
                }
                description.push_str(
                    "\nThe Gateway cannot see this folder (e.g. it runs in Docker). Set AUM_CLAW_CWD to a path on the Gateway host, e.g. /home/node/.openclaw/workspace.",
                );
            }
            self.add(self.agent.name(), &description);
            if id == "auth" || error["code"] == -32000 {
                self.add("aum", "Check your Grok Build sign-in with grok login.");
            }
            match id {
                "init" | "auth" | "thread" | "mode" => self.acp_setup_failed()?,
                "turn" => self.finish_turn(),
                _ => {}
            }
            return Ok(());
        }

        let result = &message["result"];
        match id {
            "init" if result["protocolVersion"] != 1 => {
                let name = self.agent.name();
                self.add(
                    name,
                    "Unsupported ACP protocol version. AUM supports ACP v1.",
                );
                self.acp_setup_failed()?;
            }
            "init" => {
                let cached_token = result["authMethods"].as_array().is_some_and(|methods| {
                    methods.iter().any(|method| method["id"] == "cached_token")
                });
                if cached_token {
                    self.send(request(
                        "auth",
                        "authenticate",
                        json!({
                            "methodId": "cached_token", "_meta": {"headless": true},
                        }),
                    ))?;
                } else {
                    self.acp_new_session()?;
                }
            }
            "auth" => self.acp_new_session()?,
            "thread" => {
                self.thread = result["sessionId"]
                    .as_str()
                    .filter(|id| !id.is_empty())
                    .map(str::to_owned);
                if self.thread.is_none() {
                    self.add(
                        self.agent.name(),
                        "The agent did not return an ACP session ID.",
                    );
                    self.acp_setup_failed()?;
                } else if let Some(mode) = self.approval_mode {
                    if let Some(mode_id) = approval_mode_id(&result["modes"], mode) {
                        self.send(request(
                            "mode",
                            "session/set_mode",
                            json!({"sessionId": self.thread, "modeId": mode_id}),
                        ))?;
                    } else {
                        self.add(
                            self.agent.name(),
                            "The agent did not advertise the selected approval mode.",
                        );
                        self.acp_setup_failed()?;
                    }
                } else {
                    self.start_turn()?;
                }
            }
            "mode" => self.start_turn()?,
            "turn" => {
                match result["stopReason"].as_str() {
                    Some("end_turn") => {}
                    Some("cancelled") => self.add("aum", "Interrupted."),
                    Some(reason) => self.add(self.agent.name(), &format!("Turn stopped: {reason}")),
                    None => self.add(
                        self.agent.name(),
                        "The agent did not return an ACP stop reason.",
                    ),
                }
                self.finish_turn();
            }
            _ => {}
        }
        Ok(())
    }

    fn acp_setup_failed(&mut self) -> io::Result<()> {
        self.backend = None;
        self.thread = None;
        self.finish_turn();
        self.transcript.record("backend_closed", Value::Null)
    }

    fn acp_update(&mut self, update: &Value) {
        match update["sessionUpdate"].as_str() {
            Some("agent_message_chunk") => {
                let Some(text) = update["content"]["text"].as_str() else {
                    return;
                };
                if text.is_empty() {
                    return;
                }
                let index = *self.acp_message_entry.get_or_insert(self.entries.len());
                if let Some(entry) = self.entries.get_mut(index) {
                    entry.text.push_str(text);
                } else {
                    self.add(self.agent.name(), text);
                }
            }
            Some("tool_call" | "tool_call_update") => {
                let Some(id) = update["toolCallId"].as_str() else {
                    return;
                };
                let title = update["title"].as_str();
                let status = update["status"].as_str();
                if let Some(entry) = self.entry(&update["toolCallId"]) {
                    let headline =
                        title.unwrap_or_else(|| entry.text.lines().next().unwrap_or("Tool call"));
                    if let Some(status) = status {
                        entry.text = format!("{headline}\n{status}");
                    } else if let Some(title) = title {
                        let details = entry
                            .text
                            .split_once('\n')
                            .map(|(_, details)| details)
                            .unwrap_or("");
                        entry.text = format!("{title}\n{details}");
                    }
                } else {
                    self.acp_message_entry = None;
                    self.entries.push(Entry {
                        label: "tool",
                        id: Some(id.into()),
                        text: format!(
                            "{}\n{}",
                            title.unwrap_or("Tool call"),
                            status.unwrap_or("pending")
                        ),
                        collapsed: true,
                    });
                }
            }
            Some("notice") => {
                if let Some(text) = update["message"].as_str() {
                    self.add(self.agent.name(), text);
                }
            }
            _ => {}
        }
    }
}
