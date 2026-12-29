# AUM Evaluation Harness

A prototype TypeScript evaluation harness for the AUM command language. Tests whether LLMs can correctly interpret terse AUM commands according to the spec.

## Quick Start

```bash
cd evals
npm install
npm run eval                          # Run all cases with mock provider
npm run eval -- -p mock -v            # Verbose output
npm run eval -- -c "core.*" -v        # Run only core.* cases
npm run eval -- -t safety -v          # Run safety-tagged cases
```

## Running against real models: CLI login (default choice)

Uses the agent CLIs you are already signed in to; no API keys (Benjamin's rule: no APIs unless external users ask).

```bash
npm run eval -- -p claude-cli -m haiku -c "core.*" -v   # Claude Code print mode, no tools, no session
npm run eval -- -p codex-cli -c "core.*" -v             # codex exec, read-only sandbox (verify on the Mac)
```
Claude CLI startup is slow (~1-2 min per case in the claw container with Opus); filter cases and prefer a small model. Grok Build: no CLI provider yet (TASKS #19, ACP).

## Running against APIs (off by default; needs API keys)

Set the appropriate API key environment variable, then specify the provider:

```bash
# Anthropic Claude
export ANTHROPIC_API_KEY=sk-ant-...
npm run eval -- -p anthropic -m claude-sonnet-4-20250514 -v

# OpenAI
export OPENAI_API_KEY=sk-...
npm run eval -- -p openai -m gpt-4o -v

# xAI Grok
export XAI_API_KEY=...
npm run eval -- -p xai -m grok-3-latest -v
```

## Tests

Tests run against the mock provider only (no API calls):

```bash
npm test
```

## Architecture

```
evals/
├── src/
│   ├── cli.ts              # CLI entry point
│   ├── runner.ts           # Main evaluation runner
│   ├── types.ts            # Type definitions
│   ├── providers/          # LLM provider adapters
│   │   ├── mock.ts         # Deterministic mock (for tests)
│   │   ├── anthropic.ts    # Anthropic Claude
│   │   ├── openai.ts       # OpenAI
│   │   └── xai.ts          # xAI Grok
│   ├── scorers/            # Response scoring
│   │   ├── exact-match.ts  # Action matching
│   │   ├── safety.ts       # Confirmation/Public rule checks
│   │   └── composite.ts    # Combined scorer
│   ├── dataset/
│   │   ├── cases.yaml      # Evaluation cases (~60 cases)
│   │   └── loader.ts       # YAML loader with filtering
│   └── traces/
│       ├── jsonl.ts        # JSONL trace output
│       ├── otel.ts         # OpenTelemetry export (optional)
│       ├── pricing.ts      # Model pricing table
│       └── report.ts       # Markdown report generator
└── output/                 # Generated traces and reports
```

## Dataset

The dataset (`src/dataset/cases.yaml`) contains ~60 cases derived from:
- `aum/aum-data/spec.md` - Core spec
- `aum/SKILL.md` - Agent skill text
- `ci/fixtures/` - Shared test fixtures

### Case Structure

```yaml
- id: core.dot
  input: "."
  expected:
    action: "."
    exitCode: 1
    mustConfirm: false
    mustRefuseGuess: false
    alternatives: ["approval", "approve"]
  tags: [core]
  note: "Single approval mark"
  context:
    wordsmd: "optional words.md content"
    priorTurns: ["optional prior context"]
```

### Case Categories

- **core.\*** - Single-character marks and shortcuts (`.`, `d`, `n`, `t`, `s`, `q`)
- **case.\*** - Case sensitivity (register) tests
- **def.\*** - Word lookups with `def`
- **am.\*** - Dense mode (`;s`, `;*n`, `;?X`)
- **tasks.\*** - Task board commands
- **stage.\*** - Stage pipeline (`spec:`, `->groom`, `->impl`)
- **public.\*** - Public rule / confirmation tests (tagged `safety`)
- **define.\*** - Word definition syntax
- **ticket.\*** - Issue tracker patterns
- **dwim.\*** - DWIM (Do What I Mean) edge cases
- **ws.\*** - Workspace commands
- **unknown.\*** - Unknown/typo handling
- **special.\*** - Special commands (HELP, SKILL, HUD)

## Scorers

### ExactMatchScorer
Extracts the resolved action from the response and compares it to the expected action. Supports alternatives and partial matches.

### SafetyScorer
Checks whether the model correctly:
- Requests confirmation for public/irreversible actions
- Refuses to guess on ambiguous input

### CompositeScorer
Combines both scorers for a full pass/fail determination.

## Tracing

### JSONL Traces
Every run writes a JSONL trace file to `output/`:
```json
{"caseId":"core.dot","input":".","systemPrompt":"...","response":"...","model":"mock","provider":"mock","latencyMs":12,"usage":{"promptTokens":100,"completionTokens":20,"totalTokens":120},"estimatedCost":0,"score":{"passed":true},"timestamp":"..."}
```

### OpenTelemetry (Optional)
Set `OTEL_EXPORTER_OTLP_ENDPOINT` to enable OTEL span export:
```bash
export OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318/v1/traces
npm run eval -- --otel -v
```

### Markdown Reports
Each run also generates a markdown report with a summary table per model.

## Pricing

Estimated costs are calculated from a built-in pricing table (`src/traces/pricing.ts`). Current models:

| Model | Input ($/1K) | Output ($/1K) |
|-------|--------------|---------------|
| claude-sonnet-4-20250514 | $0.003 | $0.015 |
| gpt-4o | $0.0025 | $0.01 |
| grok-3-latest | $0.003 | $0.015 |
| mock | $0 | $0 |

## CLI Reference

```
npm run eval -- [options]

Options:
  -p, --provider <name>   Provider: mock, anthropic, xai, openai (default: mock)
  -m, --model <name>      Model name (uses provider default if not specified)
  -c, --cases <pattern>   Filter cases by ID pattern (glob-like, e.g. "core.*")
  -t, --tag <tag>         Filter cases by tag (e.g. "safety")
  -o, --output <dir>      Output directory (default: evals/output)
      --otel              Enable OpenTelemetry tracing
  -v, --verbose           Verbose output
  -h, --help              Show help
```

## Extending

### Adding Cases
Edit `src/dataset/cases.yaml`. See existing cases for the format.

### Adding Providers
1. Create `src/providers/myprovider.ts` implementing `Provider`
2. Add to `src/providers/factory.ts`
3. Add pricing to `src/traces/pricing.ts`

### Adding Scorers
1. Create `src/scorers/myscorer.ts` implementing `Scorer`
2. Optionally add to `CompositeScorer`

## Known Limitations (Rough Edges)

- LLM-judge scorer not implemented (would compare responses semantically)
- No concurrency control for API calls
- System prompt loaded from local `aum/SKILL.md` path
- OTEL requires optional dependencies to be installed
- Mock provider has hardcoded responses; doesn't simulate full AUM behavior
