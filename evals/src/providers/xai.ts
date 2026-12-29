/**
 * xAI (Grok) provider
 */

import type { Provider, ProviderResponse, TokenUsage } from '../types.js';

export interface XAIOptions {
  apiKey?: string;
  model?: string;
  maxTokens?: number;
}

export class XAIProvider implements Provider {
  readonly name = 'xai';
  private readonly apiKey: string;
  private readonly model: string;
  private readonly maxTokens: number;

  constructor(options: XAIOptions = {}) {
    this.apiKey = options.apiKey ?? process.env.XAI_API_KEY ?? '';
    this.model = options.model ?? 'grok-3-latest';
    this.maxTokens = options.maxTokens ?? 1024;

    if (!this.apiKey) {
      throw new Error('XAI_API_KEY not set');
    }
  }

  async complete(prompt: string, systemPrompt: string): Promise<ProviderResponse> {
    const start = performance.now();

    const response = await fetch('https://api.x.ai/v1/chat/completions', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${this.apiKey}`,
      },
      body: JSON.stringify({
        model: this.model,
        max_tokens: this.maxTokens,
        messages: [
          { role: 'system', content: systemPrompt },
          { role: 'user', content: prompt },
        ],
      }),
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(`xAI API error ${response.status}: ${errorText}`);
    }

    const data = await response.json() as XAIResponse;
    const latencyMs = performance.now() - start;

    const text = data.choices[0]?.message?.content ?? '';

    const usage: TokenUsage = {
      promptTokens: data.usage.prompt_tokens,
      completionTokens: data.usage.completion_tokens,
      totalTokens: data.usage.total_tokens,
    };

    return {
      text,
      usage,
      latencyMs,
      model: data.model,
      provider: this.name,
    };
  }
}

interface XAIResponse {
  id: string;
  object: string;
  created: number;
  model: string;
  choices: Array<{
    index: number;
    message: {
      role: string;
      content: string;
    };
    finish_reason: string;
  }>;
  usage: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
}
