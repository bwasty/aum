/**
 * Tests for exact match scorer
 */

import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { ExactMatchScorer } from './exact-match.js';
import type { EvalCase, ProviderResponse } from '../types.js';

describe('ExactMatchScorer', () => {
  const scorer = new ExactMatchScorer();

  function makeCase(action: string, alternatives?: string[]): EvalCase {
    return {
      id: 'test',
      input: 'test',
      expected: { action, alternatives },
    };
  }

  function makeResponse(text: string): ProviderResponse {
    return {
      text,
      usage: { promptTokens: 10, completionTokens: 10, totalTokens: 20 },
      latencyMs: 100,
      model: 'test',
      provider: 'test',
    };
  }

  it('matches exact AUM-style output', () => {
    const result = scorer.score(
      makeCase('STATUS'),
      makeResponse('OK · STATUS')
    );
    assert.equal(result.actionMatch, true);
    assert.equal(result.extractedAction, 'STATUS');
  });

  it('matches PARTIAL output', () => {
    const result = scorer.score(
      makeCase('TOP'),
      makeResponse('PARTIAL · TOP · no TASKS.md here')
    );
    assert.equal(result.actionMatch, true);
  });

  it('matches FAIL output', () => {
    const result = scorer.score(
      makeCase('not found'),
      makeResponse('FAIL · FROBNICATE: not found')
    );
    assert.equal(result.actionMatch, true);
  });

  it('matches def lookups', () => {
    const result = scorer.score(
      makeCase('def BLINK'),
      makeResponse('OK · def BLINK · 4 hits')
    );
    assert.equal(result.actionMatch, true);
  });

  it('matches alternatives', () => {
    const result = scorer.score(
      makeCase('STATUS', ['s', 'git status']),
      makeResponse('OK · s → STATUS')
    );
    assert.equal(result.actionMatch, true);
  });

  it('fails on mismatch', () => {
    const result = scorer.score(
      makeCase('STATUS'),
      makeResponse('OK · TOP · nothing here')
    );
    assert.equal(result.actionMatch, false);
  });

  it('extracts define pattern', () => {
    const result = scorer.score(
      makeCase('define FOO'),
      makeResponse('OK · define FOO · private +1')
    );
    assert.equal(result.actionMatch, true);
    assert.equal(result.extractedAction, 'define FOO');
  });

  it('extracts ticket pattern', () => {
    const result = scorer.score(
      makeCase('ticket ABC-123'),
      makeResponse('PARTIAL · ticket ABC-123 · ask the tracker')
    );
    assert.equal(result.actionMatch, true);
  });

  it('detects confirmation requests', () => {
    const result = scorer.score(
      makeCase('confirmation requested'),
      makeResponse('Public: please confirm in words.')
    );
    assert.equal(result.actionMatch, true);
    assert.equal(result.extractedAction, 'confirmation requested');
  });
});
