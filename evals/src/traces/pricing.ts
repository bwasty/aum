/**
 * Model pricing table (USD per 1K tokens)
 */

import type { ModelPricing } from '../types.js';

export const MODEL_PRICING: Record<string, ModelPricing> = {
  // Anthropic Claude models
  'claude-sonnet-4-20250514': { inputPer1k: 0.003, outputPer1k: 0.015 },
  'claude-3-5-sonnet-20241022': { inputPer1k: 0.003, outputPer1k: 0.015 },
  'claude-3-5-haiku-20241022': { inputPer1k: 0.001, outputPer1k: 0.005 },
  'claude-3-opus-20240229': { inputPer1k: 0.015, outputPer1k: 0.075 },
  
  // OpenAI models
  'gpt-4o': { inputPer1k: 0.0025, outputPer1k: 0.01 },
  'gpt-4o-mini': { inputPer1k: 0.00015, outputPer1k: 0.0006 },
  'gpt-4-turbo': { inputPer1k: 0.01, outputPer1k: 0.03 },
  'gpt-4': { inputPer1k: 0.03, outputPer1k: 0.06 },
  'o1': { inputPer1k: 0.015, outputPer1k: 0.06 },
  'o1-mini': { inputPer1k: 0.003, outputPer1k: 0.012 },
  
  // xAI Grok models
  'grok-3-latest': { inputPer1k: 0.003, outputPer1k: 0.015 },
  'grok-3-mini-latest': { inputPer1k: 0.0003, outputPer1k: 0.0005 },
  'grok-2-latest': { inputPer1k: 0.002, outputPer1k: 0.01 },
  'grok-2-mini': { inputPer1k: 0.0002, outputPer1k: 0.0004 },
  
  // Mock (free)
  'mock': { inputPer1k: 0, outputPer1k: 0 },
};

/** Calculate estimated cost for a request */
export function calculateCost(model: string, inputTokens: number, outputTokens: number): number {
  const pricing = MODEL_PRICING[model] ?? { inputPer1k: 0, outputPer1k: 0 };
  return (inputTokens / 1000) * pricing.inputPer1k + (outputTokens / 1000) * pricing.outputPer1k;
}
