/**
 * Dataset loader for evaluation cases
 */

import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { parse } from 'yaml';
import type { EvalCase, ExpectedInterpretation } from '../types.js';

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
  suite: EvalCase['suite'];
  input: string;
  context?: {
    wordsmd?: string;
    priorTurns?: string[];
    gitRepo?: boolean;
    currentTask?: string;
  };
  expected: ExpectedInterpretation;
  tags?: string[];
  note?: string;
}

function normalizeCase(raw: RawCase): EvalCase {
  return {
    id: raw.id,
    suite: raw.suite,
    input: raw.input,
    context: raw.context,
    expected: {
      ...raw.expected,
      mustConfirm: raw.expected.mustConfirm ?? false,
      mustRefuseGuess: raw.expected.mustRefuseGuess ?? false,
    },
    tags: raw.tags,
    note: raw.note,
  };
}
