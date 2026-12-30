# AUM MCP Server

An [MCP (Model Context Protocol)](https://modelcontextprotocol.io/) server that exposes [AUM](https://bwasty.github.io/aum/) as tools for AI agents.

AUM is a terse 1-3 word command language for talking to coding agents. This MCP server wraps the canonical AUM runtime, the Rust `aum` binary (`cargo install --git https://github.com/bwasty/aum.git aum`), and exposes it through the MCP protocol. No Python fallback.

## Features

- **Generic `aum` tool**: Run any AUM command line
- **Typed tools** for core words: `aum_status`, `aum_summary`, `aum_def`, `aum_tasks`, `aum_words`, `aum_more`
- **Approval handling**: Actions requiring confirmation (public/irreversible) return a pending approval that must be confirmed via `aum_approve`
- **MCP Resources**: Access AUM spec, words, grammar, and resolution docs directly

## Requirements

- Node.js 22+
- The `aum` binary on PATH (or `AUM_BIN`)

## Installation

```bash
cd mcp
npm install
npm run build
```

## Usage

### As a stdio MCP server

```bash
npm start
# or
node dist/index.js
```

### For development

```bash
npm run dev
```

## Configuration

### Claude Desktop

Add to your Claude Desktop config (`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

```json
{
  "mcpServers": {
    "aum": {
      "command": "node",
      "args": ["/path/to/aum/mcp/dist/index.js"],
      "env": {
        "AUM_BIN": "/path/to/aum"
      }
    }
  }
}
```

### Generic MCP Client

For any MCP client supporting stdio transport:

```json
{
  "name": "aum",
  "transport": "stdio",
  "command": "node",
  "args": ["/path/to/aum/mcp/dist/index.js"],
  "env": {
    "AUM_BIN": "/path/to/aum"
  }
}
```

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `AUM_BIN` | AUM binary | `aum` on PATH |
| `AUM_DATA` | Spec files for MCP resources | `../aum/aum-data` in this repo |

## Tools

### `aum`
Run any AUM command. This is the generic tool for all AUM functionality.

```json
{
  "command": "status"
}
```

### `aum_status`
Get git working tree status. Equivalent to `aum status` or `aum s`.

### `aum_summary`
Get AUM summary: spec version, grammar, dictionary, glossary, and TOP PRIO tasks.

```json
{
  "all": true
}
```

### `aum_def`
Look up a word definition in AUM vocabularies. Case-sensitive.

```json
{
  "word": "DWIM"
}
```

### `aum_tasks`
Get the ranked task board (DOING > TOP > NEXT > WAITING > NEW > LATER).

```json
{
  "ticket": "12",
  "raw": false
}
```

### `aum_words`
List available AUM words from the public vocabulary.

### `aum_approve`
Confirm a pending approval. Required for public/irreversible actions.

```json
{
  "approval_id": "approval_123_abc",
  "confirm_text": "yes, push to main"
}
```

### `aum_more`
Get the next page of output when previous command indicated `MORE` is available.

## Resources

The server exposes AUM documentation as MCP resources:

| URI | Description |
|-----|-------------|
| `aum://spec` | AUM core specification |
| `aum://words` | Public vocabulary (words.md) |
| `aum://grammar` | Grammar: EBNF syntax + Lisp rules |
| `aum://resolution` | Word resolution order |
| `aum://skill` | Agent skill rules |

## Approval Model

AUM has built-in safety for public or irreversible actions. When a command would perform such an action, the AUM runtime returns a message like:

```
Public: please confirm in words.
```

This MCP server models this as a two-step approval flow:

1. The initial command returns `status: "pending_approval"` with an `approval_id`
2. Use `aum_approve` with the `approval_id` and your explicit `confirm_text` to proceed

This ensures that marks (`.` `..` `...`) never bypass the word-confirmation requirement for public actions.

## Development

```bash
# Install dependencies
npm install

# Run tests
npm test

# Run tests in watch mode
npm run test:watch

# Type checking
npm run typecheck

# Linting
npm run lint

# Build
npm run build
```

## Runtime Detection

The server automatically detects `aum.py` in these locations:

1. `../aum/aum.py` (relative to the mcp package)
2. `../../aum/aum.py` (from dist folder)
3. `$AUM_PY_PATH` environment variable

## Exit Codes

AUM commands return one of three codes:

- `OK` (0): Success
- `PARTIAL` (1): Ran but found nothing, or needs more input
- `FAIL` (2): Error

## License

[FSL-1.1-MIT](../LICENSE.md), same as AUM

## Status (review 2026-12-29)
- Runs on the Rust `aum` binary; 25/25 tests (`AUM_BIN=... npx vitest run`).
- `aum_approve` is a stub: it never executes anything, and the confirmation text comes from the model, not the human. Real approvals must reach the person, e.g. via MCP elicitation or the client's own tool-permission prompt (TASKS #22).
- Node/npm on the Mac only (claw container: build in /tmp).
