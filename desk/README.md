# AUM Desktop

AUM Desktop opens a conversation with Codex, Grok Build, or Claw (Alethe) in the project where
you run `aum ui`. Send a message to the selected agent, or start a line with
`;` to run a dense AUM command locally. Try `;s` for Git status.

The Sessions sidebar lists saved conversations for the current project. Select a
past session to read it, or use **New** to start a conversation. AUM stores
sessions in `${XDG_STATE_HOME:-~/.local/state}/aum/sessions/`.

The desktop remembers the agent and each agent's approval mode. Changing either
starts a new session. Codex uses workspace-write with on-request approvals in
**Auto**, and read-only with untrusted approvals in **Ask**. Grok Build uses
its advertised Agent (or Auto) and Ask modes. Claw uses the Gateway’s
configured policy. For a tool permission request,
press **Approve** (`.`) to allow it once or **Decline** (Esc). **Interrupt**
stops the current turn.

The composer accepts these marks as typed input or from its modifier bar.
Use **Hide modifiers** to tuck the bar away. The choice persists across launches.

- Send `.` by itself to approve a pending tool request once.
- Start with `;` to run a local AUM command.
- End an agent or shell request with `?` to preview it locally.
- Start with `!` to request the agent's shell tool, or end with `!` to give
  the agent an explicit go-ahead. Shift-click the button to add the prefix
  to an existing draft.
- In agent mode, `:` is double approval, `::` is fourth-level approval,
  and `:::` is sign-off.

Use **Board** to view the project's tasks, or **Tools** to open Trace, Evals,
and MCP.

## Run on macOS

Build AUM Desktop with Node.js, Rust, and Xcode Command Line Tools.

```sh
cd desk
npm ci
npm run build
cargo build --locked --release --features tauri/custom-protocol --manifest-path src-tauri/Cargo.toml
```

Install the resulting `src-tauri/target/release/aum-desktop` binary beside the Rust
`aum` binary or on `PATH`. Then run `aum ui` or `aum desktop` in the project
folder. On Linux, both commands report that the build has no desktop UI.

Run `npm run tauri dev` for frontend development with a Vite dev server.
Run `npm test` for frontend tests and
`cargo test --manifest-path src-tauri/Cargo.toml` for the Tauri backend.

## Trace, evals, and MCP

Open **Tools → Trace** to inspect the live session's turns. Latency includes time
spent waiting for approval. Token totals appear when the backend reports usage.
**Export run as JSON** writes a private trace summary beside the session JSONL.

For **Evals** and **MCP**, set up the companion projects on the Mac:

```sh
(cd evals && npm install)
(cd mcp && npm ci && npm run build)
```

The desk binary uses the checkout it was built from by default. To use a
different checkout, set `AUM_WORKBENCH_ROOT` to its absolute path before running
`aum ui`. Node and the installed agent CLI must be on PATH. The eval pane uses
the signed-in Claude CLI (Haiku) or Codex CLI and requires a filter matching at
most five cases. In MCP, the tool list comes from the live server and **Run
aum_status** reads Git status in the directory where you opened the desk.

## License

[FSL-1.1-MIT](../LICENSE.md)
