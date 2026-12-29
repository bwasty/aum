# AUM desk

A desktop application for the AUM command language, built with Tauri 2 + TypeScript + Vite.

## Features

- **Command palette**: Input line with completion over known AUM words
- **Output pane**: Shows AUM output unchanged in monospace font
- **History list**: Clickable history of previous commands
- **Stage view**: Shows TASKS.md content (ranked tasks)
- **Approval buttons**: Explicit `.` `..` `...` buttons when AUM asks for approval
- **Suggestions**: Shows suggested next command with ⏎ to run

## Prerequisites

### Linux (Ubuntu/Debian)

```bash
sudo apt update
sudo apt install libwebkit2gtk-4.1-dev build-essential curl wget file \
  libssl-dev libgtk-3-dev libayatana-appindicator3-dev librsvg2-dev
```

### macOS

Xcode Command Line Tools:
```bash
xcode-select --install
```

### Windows

- WebView2 (usually pre-installed on Windows 10/11)
- Visual Studio Build Tools with "Desktop development with C++" workload

## Development

Install dependencies:

```bash
npm install
```

Run in development mode (requires the prerequisites above):

```bash
npm run tauri dev
```

This starts the Vite dev server and opens the Tauri window.

## Building

Build for production:

```bash
npm run tauri build
```

The built application will be in `src-tauri/target/release/bundle/`.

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

- `execute_command(line)`: Execute an AUM command and return result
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
