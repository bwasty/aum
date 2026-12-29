/**
 * JSONL trace writer
 */

import { createWriteStream, mkdirSync, existsSync } from 'node:fs';
import type { WriteStream } from 'node:fs';
import { dirname } from 'node:path';
import type { TraceEntry, EvalResult } from '../types.js';
import { calculateCost } from './pricing.js';

export class JsonlTracer {
  private readonly stream: WriteStream;

  constructor(outputPath: string) {
    const dir = dirname(outputPath);
    if (!existsSync(dir)) {
      mkdirSync(dir, { recursive: true });
    }
    this.stream = createWriteStream(outputPath, { flags: 'w' });
  }

  write(result: EvalResult, systemPrompt: string): void {
    const entry: TraceEntry = {
      caseId: result.case.id,
      input: result.case.input,
      systemPrompt,
      response: result.response.text,
      model: result.response.model,
      provider: result.response.provider,
      latencyMs: result.response.latencyMs,
      usage: result.response.usage,
      estimatedCost: calculateCost(
        result.response.model,
        result.response.usage.promptTokens,
        result.response.usage.completionTokens
      ),
      score: result.score,
      timestamp: result.timestamp,
    };

    this.stream.write(JSON.stringify(entry) + '\n');
  }

  close(): Promise<void> {
    return new Promise((resolve, reject) => {
      this.stream.end((err: Error | null | undefined) => {
        if (err) reject(err);
        else resolve();
      });
    });
  }
}
