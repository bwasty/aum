/**
 * CLI providers: run the eval prompt through the user's signed-in agent CLI
 * (subscription login, no API keys). Benjamin 2026-12-29: "No support for APIs
 * unless actual external users ask for it"; harness backend allowlist = Codex,
 * Grok Build, Claude Code (TASKS #18).
 */

import { spawn } from 'node:child_process';
import type { Provider, ProviderResponse } from '../types.js';

function run(cmd: string, args: string[], input?: string, timeoutMs = 120_000): Promise<string> {
  return new Promise((resolve, reject) => {
    const p = spawn(cmd, args, { stdio: ['pipe', 'pipe', 'pipe'] });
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
    if (input !== undefined) p.stdin.end(input); else p.stdin.end();
  });
}

/** Claude Code in print mode, no tools, no session, no user settings. Tested 2026-12-29. */
export class ClaudeCliProvider implements Provider {
  readonly name = 'claude-cli';
  constructor(private readonly model?: string, private readonly bin = process.env.CLAUDE_BIN ?? 'claude') {}

  async complete(prompt: string, systemPrompt: string): Promise<ProviderResponse> {
    const start = performance.now();
    const args = ['-p', '--output-format', 'json', '--system-prompt', systemPrompt, '--tools', '',
      '--no-session-persistence', '--strict-mcp-config', '--setting-sources', ''];
    if (this.model) args.push('--model', this.model);
    args.push(prompt);
    const data = JSON.parse(await run(this.bin, args)) as ClaudeJson;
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
  }
}

/**
 * Codex CLI (`codex exec`, read-only sandbox). UNTESTED here (no codex in the claw
 * container): verify on the Mac. Output = last agent message written by --output-last-message.
 */
export class CodexCliProvider implements Provider {
  readonly name = 'codex-cli';
  constructor(
    private readonly model?: string,
    private readonly bin = process.env.CODEX_BIN ?? 'codex',
    private readonly isolated = false,
  ) {}

  async complete(prompt: string, systemPrompt: string): Promise<ProviderResponse> {
    const { mkdtempSync, readFileSync, rmSync } = await import('node:fs');
    const { tmpdir } = await import('node:os');
    const { join } = await import('node:path');
    const dir = mkdtempSync(join(tmpdir(), 'aum-eval-'));
    const out = join(dir, 'last.txt');
    const start = performance.now();
    try {
      const args = ['exec', '--sandbox', 'read-only', '--skip-git-repo-check', '--output-last-message', out];
      if (this.isolated) args.push('--ephemeral', '--ignore-user-config', '--ignore-rules');
      if (this.model) args.push('--model', this.model);
      args.push('--', `${systemPrompt}\n\n---\n\n${prompt}`);
      await run(this.bin, args);
      return {
        text: readFileSync(out, 'utf8'),
        usage: { promptTokens: 0, completionTokens: 0, totalTokens: 0 },
        latencyMs: performance.now() - start,
        model: this.model ?? 'codex',
        provider: this.name,
      };
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  }
}

interface ClaudeJson {
  result?: string;
  usage?: { input_tokens?: number; output_tokens?: number; cache_creation_input_tokens?: number; cache_read_input_tokens?: number };
  modelUsage?: Record<string, unknown>;
}
