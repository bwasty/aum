/**
 * CLI providers: run the eval prompt through the user's signed-in agent CLI
 * (subscription login, no API keys). Benjamin 2026-12-29: "No support for APIs
 * unless actual external users ask for it"; harness backend allowlist = Codex,
 * Grok Build, Claude Code (TASKS #18).
 */

import { execFileSync, spawn, spawnSync } from 'node:child_process';
import type { Provider, ProviderResponse } from '../types.js';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

function subscriptionEnv(): NodeJS.ProcessEnv {
  const env = { ...process.env };
  for (const key of ['ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'ANTHROPIC_BASE_URL',
    'CLAUDE_CODE_USE_BEDROCK', 'CLAUDE_CODE_USE_VERTEX', 'CLAUDE_CODE_USE_FOUNDRY',
    'OPENAI_API_KEY', 'OPENAI_BASE_URL', 'CODEX_API_KEY']) {
    delete env[key];
  }
  return env;
}

function run(cmd: string, args: string[], cwd: string, input?: string, timeoutMs = 120_000): Promise<string> {
  return new Promise((resolve, reject) => {
    const p = spawn(cmd, args, { cwd, env: subscriptionEnv(), stdio: ['pipe', 'pipe', 'pipe'] });
    let out = '';
    let err = '';
    const t = setTimeout(() => { p.kill('SIGKILL'); reject(new Error(`${cmd} timed out`)); }, timeoutMs);
    p.stdout.on('data', (d) => { out += d.toString(); });
    p.stderr.on('data', (d) => { err += d.toString(); });
    p.on('error', (e) => { clearTimeout(t); reject(e); });
    p.on('close', (code) => {
      clearTimeout(t);
      if (code !== 0) reject(new Error(`${cmd} exited ${code}: ${err.slice(0, 500)}`));
      else resolve(out);
    });
    p.stdin.on('error', () => { /* The child exit supplies the diagnostic. */ });
    p.stdin.end(input);
  });
}

/** Claude Code in print mode, no tools, no session, no user settings. Tested 2026-12-29. */
export class ClaudeCliProvider implements Provider {
  readonly name = 'claude-cli';
  constructor(private readonly model?: string, private readonly bin = process.env.CLAUDE_BIN ?? 'claude') {
    const auth = JSON.parse(execFileSync(bin, ['auth', 'status'], {
      env: subscriptionEnv(), encoding: 'utf8', timeout: 15_000, stdio: ['ignore', 'pipe', 'ignore'],
    }));
    if (!auth.loggedIn || auth.authMethod !== 'claude.ai' || !auth.subscriptionType) {
      throw new Error('Sign in to Claude CLI with a Claude subscription.');
    }
  }

  async complete(prompt: string, systemPrompt: string): Promise<ProviderResponse> {
    const start = performance.now();
    const args = ['-p', '--output-format', 'json', '--system-prompt', systemPrompt, '--tools', '',
      '--no-session-persistence', '--strict-mcp-config', '--setting-sources', ''];
    if (this.model) args.push('--model', this.model);
    args.push('--', prompt);
    const cwd = mkdtempSync(join(tmpdir(), 'aum-eval-'));
    try {
      const data = JSON.parse(await run(this.bin, args, cwd)) as ClaudeJson;
      if (data.is_error) throw new Error(data.result ?? 'Claude returned an error');
      const u = data.usage ?? {};
      const promptTokens = (u.input_tokens ?? 0) + (u.cache_creation_input_tokens ?? 0) + (u.cache_read_input_tokens ?? 0);
      const completionTokens = u.output_tokens ?? 0;
      return {
        text: data.result ?? '',
        usage: { promptTokens, completionTokens, totalTokens: promptTokens + completionTokens },
        latencyMs: performance.now() - start,
        model: Object.keys(data.modelUsage ?? {})[0] ?? this.model ?? 'claude',
        provider: this.name,
      };
    } finally {
      rmSync(cwd, { recursive: true, force: true });
    }
  }
}

interface CodexEvent {
  type: string;
  item?: { type: string; text?: string };
  usage?: { input_tokens: number; output_tokens: number };
}

/** Codex runs each case in a fresh session with tool execution disabled. */
export class CodexCliProvider implements Provider {
  readonly name = 'codex-cli';
  private readonly model: string;
  private readonly catalog: Record<string, unknown>;

  constructor(model?: string, private readonly bin = process.env.CODEX_BIN ?? 'codex') {
    const options = { env: subscriptionEnv(), encoding: 'utf8' as const, timeout: 15_000 };
    const auth = spawnSync(bin, ['login', 'status'], options);
    if (auth.error) throw auth.error;
    if (auth.status !== 0 || !`${auth.stdout}
${auth.stderr}`.includes('Logged in using ChatGPT')) {
      throw new Error('Sign in to Codex CLI with ChatGPT.');
    }

    const { models } = JSON.parse(execFileSync(bin, ['debug', 'models', '--bundled'], {
      ...options, maxBuffer: 8 * 1024 * 1024, stdio: ['ignore', 'pipe', 'ignore'],
    })) as { models: Array<Record<string, unknown> & { slug: string }> };
    const selected = model ? models.find(entry => entry.slug === model) : models[0];
    if (!selected) throw new Error(`Model ${model} is missing from the installed Codex CLI catalog`);
    this.model = selected.slug;
    this.catalog = {
      ...selected,
      shell_type: 'disabled',
      apply_patch_tool_type: null,
      experimental_supported_tools: [],
      node_repl_disabled: true,
      supports_search_tool: false,
      tool_mode: null,
    };
  }

  async complete(prompt: string, systemPrompt: string): Promise<ProviderResponse> {
    const dir = mkdtempSync(join(tmpdir(), 'aum-eval-'));
    const catalog = join(dir, 'models.json');
    const instructions = join(dir, 'instructions.md');
    const start = performance.now();
    try {
      writeFileSync(catalog, JSON.stringify({ models: [this.catalog] }));
      writeFileSync(instructions, systemPrompt);
      const args = [
        '--ask-for-approval', 'never', 'exec', '--json', '--ephemeral', '--ignore-user-config',
        '--ignore-rules', '--no-read-memories', '--no-subagents', '--sandbox', 'read-only',
        '--skip-git-repo-check', '--web-search', 'disabled', '--model', this.model, '--effort', 'low',
        '-c', `model_catalog_json=${JSON.stringify(catalog)}`,
        '-c', `model_instructions_file=${JSON.stringify(instructions)}`,
        '-c', `sqlite_home=${JSON.stringify(dir)}`,
        '-c', `log_dir=${JSON.stringify(dir)}`,
      ];
      for (const feature of ['shell_tool', 'unified_exec', 'apps', 'hooks', 'goals']) {
        args.push('--disable', feature);
      }
      args.push('--', '-');
      const output = await run(this.bin, args, dir, prompt);
      const events = output.trim().split('\n').map(line => JSON.parse(line) as CodexEvent);
      const items = events.filter(event => event.type === 'item.completed').map(event => event.item);
      if (items.some(item => item && !['agent_message', 'reasoning'].includes(item.type))) {
        throw new Error('Codex emitted a non-text item during a tool-free eval');
      }
      const text = items.filter(item => item?.type === 'agent_message').at(-1)?.text;
      const usage = events.find(event => event.type === 'turn.completed')?.usage;
      if (!text || !usage) throw new Error('Codex did not complete a text turn');
      return {
        text,
        usage: {
          promptTokens: usage.input_tokens,
          completionTokens: usage.output_tokens,
          totalTokens: usage.input_tokens + usage.output_tokens,
        },
        latencyMs: performance.now() - start,
        model: this.model,
        provider: this.name,
      };
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  }
}

interface ClaudeJson {
  is_error?: boolean;
  result?: string;
  usage?: { input_tokens?: number; output_tokens?: number; cache_creation_input_tokens?: number; cache_read_input_tokens?: number };
  modelUsage?: Record<string, unknown>;
}
