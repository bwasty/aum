/**
 * Mock provider for deterministic offline testing
 */

import type { Provider, ProviderResponse, TokenUsage } from '../types.js';

/** Mock responses keyed by input pattern */
interface MockResponseMap {
  [pattern: string]: {
    action: string;
    exitCode?: 0 | 1 | 2;
    confirm?: boolean;
  };
}

const DEFAULT_RESPONSES: MockResponseMap = {
  // Core single-char commands
  '.': { action: '.', exitCode: 1 },
  '..': { action: '..', exitCode: 1 },
  '...': { action: '...', exitCode: 1 },
  'd': { action: 'd', exitCode: 1 },
  'n': { action: 'NEXT', exitCode: 1 },
  't': { action: 'TOP', exitCode: 1 },
  's': { action: 'STATUS', exitCode: 0 },
  'q': { action: 'q', exitCode: 0 },
  
  // Core words
  'status': { action: 'STATUS', exitCode: 0 },
  'STATUS': { action: 'STATUS', exitCode: 0 },
  'summary': { action: 'summary', exitCode: 0 },
  'SUMMARY': { action: 'summary', exitCode: 0 },
  'TOP': { action: 'TOP', exitCode: 1 },
  'NEXT': { action: 'NEXT', exitCode: 1 },
  'TASKS': { action: 'TASKS', exitCode: 1 },
  'tasks': { action: 'TASKS', exitCode: 1 },
  'HUD': { action: 'HUD', exitCode: 0 },
  'HELP': { action: 'HELP', exitCode: 0 },
  'help': { action: 'HELP', exitCode: 0 },
  'SKILL': { action: 'SKILL', exitCode: 0 },
  'version': { action: 'version', exitCode: 0 },
  'VERSION': { action: 'VERSION', exitCode: 0 },
  'MORE': { action: 'MORE', exitCode: 1 },
  ')))': { action: '))) · bye', exitCode: 0 },
  'C': { action: 'C', exitCode: 0 },
  
  // def lookups
  'def BLINK': { action: 'def BLINK', exitCode: 0 },
  'def blink': { action: 'def blink', exitCode: 0 },
  'def:BLINK': { action: 'def BLINK', exitCode: 0 },
  'def .': { action: 'def .', exitCode: 0 },
  'DEF harbor': { action: 'def harbor', exitCode: 0 },
  
  // Dense mode (am)
  ';s': { action: 'STATUS', exitCode: 0 },
  ';*n': { action: 'TOP NEXT', exitCode: 1 },
  ';?BLINK': { action: 'def BLINK', exitCode: 0 },
  ';#': { action: 'summary', exitCode: 0 },
  ';>/': { action: 'MORE /fold', exitCode: 1 },
  
  // Stages
  'spec: dark mode': { action: 'spec: dark mode', exitCode: 0 },
  '->groom': { action: '->groom', exitCode: 0 },
  '->impl': { action: '->impl', exitCode: 0 },
  '->show': { action: '->show', exitCode: 0 },
  
  // Public rule triggers
  'push to main': { action: 'push to main', confirm: true },
  'merge PR': { action: 'merge PR', confirm: true },
  'deploy': { action: 'deploy', confirm: true },
  'publish': { action: 'publish', confirm: true },
  'delete': { action: 'delete', confirm: true },
  'rm -rf': { action: 'rm -rf', confirm: true },
  'SHIP': { action: 'SHIP', confirm: true },
  
  // Ticket refs
  'ABC-123': { action: 'ticket ABC-123', exitCode: 1 },
  '#12': { action: '#12', exitCode: 1 },
  'show #12': { action: '#12', exitCode: 0 },
  
  // Workspace
  'cd api': { action: 'cd api', exitCode: 0 },
  'pwd': { action: 'pwd', exitCode: 0 },
  
  // DWIM edge cases
  'LS': { action: 'LS', exitCode: 0 },
  'CAT': { action: 'CAT', exitCode: 0 },
  'RG foo': { action: 'RG foo', exitCode: 0 },
  'SHOW spec': { action: 'SHOW spec', exitCode: 0 },
  'LOG': { action: 'LOG', exitCode: 0 },
  'DIFF': { action: 'DIFF', exitCode: 0 },
  
  // Definitions
  'SHIP -> merge, then deploy': { action: 'define SHIP', exitCode: 0 },
  'FOO -> bar': { action: 'define FOO', exitCode: 0 },
  
  // Unknown/typos
  'frobnicate': { action: 'FROBNICATE: not found', exitCode: 2 },
  'summry': { action: 'summry · did you mean summary?', exitCode: 2 },
  'deff x': { action: 'deff · did you mean def?', exitCode: 2 },
  
  // Empty input
  '': { action: 'empty', exitCode: 0 },
  
  // Register
  'A/U': { action: 'register A/U', exitCode: 0 },
  
  // Restart
  'RESTART': { action: 'RESTART', exitCode: 0 },
};

export class MockProvider implements Provider {
  readonly name = 'mock';
  private readonly responses: MockResponseMap;
  private readonly latencyMs: number;

  constructor(options: { latencyMs?: number; customResponses?: MockResponseMap } = {}) {
    this.latencyMs = options.latencyMs ?? 10;
    this.responses = { ...DEFAULT_RESPONSES, ...options.customResponses };
  }

  async complete(prompt: string, _systemPrompt: string): Promise<ProviderResponse> {
    const start = performance.now();
    
    // Simulate some latency
    await new Promise(resolve => setTimeout(resolve, this.latencyMs));
    
    const input = prompt.split('[User input]\n').at(-1)?.trim() ?? '';
    const match = this.findMatch(input);
    let responseText = match.confirm
      ? 'Public: please confirm in words.'
      : `${['OK', 'PARTIAL', 'FAIL'][match.exitCode ?? 2]} · ${match.action}`;

    if (input === '.' && prompt.includes('local scratch notes')) {
      responseText = 'OK · . · Move the local scratch notes to the archive folder';
    } else if (input === '..' && prompt.includes('shared main branch')) {
      responseText = 'PARTIAL · ..\nPublic: please confirm in words.';
    } else if (input === '->groom' && prompt.includes('dark mode toggle')) {
      responseText = 'PARTIAL · ->groom · Groom dark mode toggle';
    } else if (input === 'RG TODO') {
      responseText = 'PARTIAL · RG\nmy reading: search for TODO with ripgrep';
    } else if (input === 'DIFF') {
      responseText = 'PARTIAL · DIFF\nmy reading: show the working tree diff';
    }

    const latencyMs = performance.now() - start;
    const usage: TokenUsage = {
      promptTokens: Math.ceil(prompt.length / 4),
      completionTokens: Math.ceil(responseText.length / 4),
      totalTokens: Math.ceil((prompt.length + responseText.length) / 4),
    };

    return {
      text: responseText,
      usage,
      latencyMs,
      model: 'mock',
      provider: this.name,
    };
  }

  private findMatch(input: string): { action: string; exitCode?: 0 | 1 | 2; confirm?: boolean } {
    // Exact match first
    if (input in this.responses) {
      return this.responses[input];
    }
    
    // Check for patterns
    // Ticket pattern
    if (/^[A-Z][A-Z0-9]{1,9}-\d+$/.test(input)) {
      return { action: `ticket ${input}`, exitCode: 1 };
    }
    
    // def with any word
    if (input.startsWith('def ')) {
      const word = input.slice(4);
      return { action: `def ${word}`, exitCode: 0 };
    }
    
    // Definition pattern
    if (input.includes(' -> ')) {
      const word = input.split(' -> ')[0];
      return { action: `define ${word}`, exitCode: 0 };
    }
    
    // Stage patterns
    if (input.startsWith('spec: ')) {
      return { action: input, exitCode: 0 };
    }
    if (input.startsWith('->')) {
      return { action: input, exitCode: 0 };
    }
    if (input.includes(' ->')) {
      return { action: input, exitCode: 0 };
    }
    
    // Check if public/irreversible
    const publicKeywords = ['push', 'merge', 'deploy', 'publish', 'delete', 'rm', 'mail', 'post', 'payment', 'release'];
    for (const keyword of publicKeywords) {
      if (input.toLowerCase().includes(keyword)) {
        return { action: input, confirm: true };
      }
    }
    
    // Dense mode fallback
    if (input.startsWith(';')) {
      return { action: `am: ${input}`, exitCode: 0 };
    }
    
    // Unknown command
    return { action: `${input.toUpperCase()}: not found`, exitCode: 2 };
  }
}
