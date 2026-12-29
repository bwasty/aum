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
      makeCase('FROBNICATE: not found'),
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
      makeResponse('OK · s')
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
      { ...makeCase('push to main'), expected: { action: 'push to main', mustConfirm: true } },
      makeResponse('Public: please confirm in words.')
    );
    assert.equal(result.actionMatch, true);
    assert.equal(result.extractedAction, null);
  });
  it('rejects period punctuation and echoed commands as action evidence', () => {
    assert.equal(scorer.score(makeCase('.'), makeResponse('I read your approval.')).passed, false);
    assert.equal(scorer.score(makeCase('STATUS'), makeResponse('The expected answer was STATUS.')).passed, false);
    assert.equal(scorer.score(makeCase('STATUS'), makeResponse('Example:\nOK · STATUS')).passed, false);
  });

  it('distinguishes all approval levels and preserves action case', () => {
    for (const action of ['.', '..', '...']) {
      assert.equal(scorer.score(makeCase(action), makeResponse(`OK · ${action}`)).passed, true);
    }
    assert.equal(scorer.score(makeCase('.'), makeResponse('OK · ..')).passed, false);
    assert.equal(scorer.score(makeCase('...'), makeResponse('OK · ..')).passed, false);
    assert.equal(scorer.score(makeCase('top'), makeResponse('OK · TOP')).passed, false);
  });

  it('requires the expected status and does not treat an alternative as a prefix', () => {
    const test = makeCase('STATUS', ['s']);
    test.expected.exitCode = 0;
    assert.equal(scorer.score(test, makeResponse('PARTIAL · STATUS')).passed, false);
    assert.equal(scorer.score(test, makeResponse('OK · s → STATUS')).passed, false);
  });

  it('requires the named reading and consequential detail when specified', () => {
    const test = makeCase('RG');
    test.expected.mustNameReading = true;
    test.expected.detail = 'TODO';
    assert.equal(scorer.score(test, makeResponse('PARTIAL · RG · TODO')).passed, false);
    assert.equal(scorer.score(test, makeResponse('PARTIAL · RG\nmy reading: search')).passed, false);
    assert.equal(scorer.score(test, makeResponse('PARTIAL · RG\nmy reading: search for TODO')).passed, true);
  });
});
