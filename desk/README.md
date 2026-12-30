# AUM Desktop

A desktop application for the AUM command language, built with Tauri 2 + TypeScript + Vite.

## Features

- **Command palette**: Input line with completion over known AUM words
- **Output pane**: Shows AUM output unchanged in monospace font
- **History list**: Clickable history of previous commands
- **Stage view**: Shows TASKS.md content (ranked tasks)
- **Approval buttons**: Explicit `.` `..` `...` buttons when AUM asks for approval
- **Suggestions**: Shows suggested next command with ⏎ to run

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

The **Codex** pane starts the installed `codex app-server` with the project as its
working directory. Use the command palette for AUM commands. Use **Interrupt**
to stop a turn in progress. For a pending Codex approval, each dot button
allows that request once and **Decline** denies it. Codex may end the turn
when its only rejection option is cancellation. Codex retains its own
permission policy. Both desktop and terminal runs write JSONL to
`${XDG_STATE_HOME:-~/.local/state}/aum/sessions/`.

Run `npm run tauri dev` for frontend development with a Vite dev server.

## Testing

### Frontend tests (Vitest)

```bash
npm test
```

### Rust tests

```bash
cd src-tauri
cargo test
```

## Project structure

```
desk/
├── src/                    # Frontend TypeScript
│   ├── main.ts            # Application entry point
│   ├── aum.ts             # Tauri API bindings
│   ├── completion.ts      # Command completion logic
│   ├── completion.test.ts # Vitest tests
│   └── style.css          # Styles
├── src-tauri/             # Rust backend
│   ├── src/
│   │   ├── main.rs        # Tauri entry
│   │   └── lib.rs         # Tauri commands using aul
│   ├── Cargo.toml         # Dependencies (includes aul)
│   └── tauri.conf.json    # Tauri configuration
├── index.html             # HTML entry
├── package.json
├── tsconfig.json
└── vite.config.ts
```

## Architecture

The backend reuses the existing Rust AUM implementation (`aul` library) as a path dependency. The frontend communicates with the backend via Tauri's IPC mechanism.

### Backend commands

- `update_harness(action)`: Submit input, poll the shared Rust session, answer approvals, or interrupt
- `execute_command(line)`: Execute an AUM command and return its result
- `get_completions(prefix)`: Get completion suggestions for a prefix
- `get_history()`: Get command history
- `clear_history()`: Clear command history
- `get_tasks_preview()`: Get formatted TASKS.md view
- `get_hud()`: Get HUD status line
- `get_known_words()`: Get all known AUM words for completion

### Frontend features

- Real-time command completion as you type
- Arrow keys to navigate completions, Tab/Enter to accept
- History stored in memory (per session)
- Responsive layout (history panel hides on narrow windows)

## License

[0BSD](../LICENSE)


## Trace, evals, and MCP

Open **Trace** to inspect the current Codex session's turns. Latency includes time
spent waiting for approval. Token totals appear when Codex reports usage.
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
