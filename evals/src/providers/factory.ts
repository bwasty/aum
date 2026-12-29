/**
 * Provider factory
 */

import type { Provider } from '../types.js';
import { MockProvider } from './mock.js';
import { AnthropicProvider } from './anthropic.js';
import { OpenAIProvider } from './openai.js';
import { XAIProvider } from './xai.js';
import { ClaudeCliProvider, CodexCliProvider } from './cli.js';

export interface ProviderOptions {
  provider: 'mock' | 'claude-cli' | 'codex-cli' | 'anthropic' | 'openai' | 'xai';
  model?: string;
  apiKey?: string;
}

export function createProvider(options: ProviderOptions): Provider {
  switch (options.provider) {
    case 'mock':
      return new MockProvider();
    case 'claude-cli':
      return new ClaudeCliProvider(options.model);
    case 'codex-cli':
      return new CodexCliProvider(options.model);
    case 'anthropic':
      return new AnthropicProvider({ model: options.model, apiKey: options.apiKey });
    case 'openai':
      return new OpenAIProvider({ model: options.model, apiKey: options.apiKey });
    case 'xai':
      return new XAIProvider({ model: options.model, apiKey: options.apiKey });
    default:
      throw new Error(`Unknown provider: ${options.provider}`);
  }
}
