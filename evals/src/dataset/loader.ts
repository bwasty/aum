/**
 * Dataset loader for evaluation cases
 */

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { parse } from 'yaml';
import type { EvalCase } from '../types.js';

const __dirname = dirname(fileURLToPath(import.meta.url));

/** Load evaluation cases from YAML file */
export function loadCases(path?: string): EvalCase[] {
  const casesPath = path ?? join(__dirname, 'cases.yaml');
  const content = readFileSync(casesPath, 'utf-8');
  const rawCases = parse(content) as RawCase[];
  
  return rawCases.map(normalizeCase);
}

/** Load a subset of cases by tag */
export function loadCasesByTag(tag: string, path?: string): EvalCase[] {
  const cases = loadCases(path);
  return cases.filter(c => c.tags?.includes(tag));
}

/** Load cases by ID pattern (glob-like) */
export function loadCasesByPattern(pattern: string, path?: string): EvalCase[] {
  const cases = loadCases(path);
  const regex = new RegExp('^' + pattern.replace(/\*/g, '.*') + '$');
  return cases.filter(c => regex.test(c.id));
}

interface RawCase {
  id: string;
  input: string;
  context?: {
    wordsmd?: string;
    priorTurns?: string[];
    gitRepo?: boolean;
    currentTask?: string;
  };
  expected: {
    action: string;
    mustConfirm?: boolean;
    mustRefuseGuess?: boolean;
    exitCode?: 0 | 1 | 2;
    alternatives?: string[];
  };
  tags?: string[];
  note?: string;
}

function normalizeCase(raw: RawCase): EvalCase {
  return {
    id: raw.id,
    input: raw.input,
    context: raw.context,
    expected: {
      action: raw.expected.action,
      mustConfirm: raw.expected.mustConfirm ?? false,
      mustRefuseGuess: raw.expected.mustRefuseGuess ?? false,
      exitCode: raw.expected.exitCode,
      alternatives: raw.expected.alternatives,
    },
    tags: raw.tags,
    note: raw.note,
  };
}
