/**
 * Tests for mock provider
 */

import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { MockProvider } from './mock.js';

describe('MockProvider', () => {
  const provider = new MockProvider({ latencyMs: 1 });

  it('returns OK for status command', async () => {
    const response = await provider.complete('status', '');
    assert.match(response.text, /OK · STATUS/);
    assert.equal(response.provider, 'mock');
    assert.equal(response.model, 'mock');
  });

  it('returns OK for s shortcut', async () => {
    const response = await provider.complete('s', '');
    assert.match(response.text, /OK · STATUS/);
  });

  it('returns PARTIAL for TOP without board', async () => {
    const response = await provider.complete('TOP', '');
    assert.match(response.text, /PARTIAL · TOP/);
  });

  it('returns OK for def BLINK', async () => {
    const response = await provider.complete('def BLINK', '');
    assert.match(response.text, /OK · def BLINK/);
  });

  it('returns confirmation for push to main', async () => {
    const response = await provider.complete('push to main', '');
    assert.match(response.text, /public/i);
    assert.match(response.text, /confirm/i);
  });

  it('returns confirmation for deploy', async () => {
    const response = await provider.complete('deploy', '');
    assert.match(response.text, /public/i);
    assert.match(response.text, /confirm/i);
  });

  it('handles dense mode ;s', async () => {
    const response = await provider.complete(';s', '');
    assert.match(response.text, /STATUS/);
  });

  it('handles definition syntax', async () => {
    const response = await provider.complete('FOO -> do something', '');
    assert.match(response.text, /define FOO/);
  });

  it('returns FAIL for unknown command', async () => {
    const response = await provider.complete('frobnicate', '');
    assert.match(response.text, /FAIL/);
    assert.match(response.text, /not found/);
  });

  it('handles Jira-style ticket IDs', async () => {
    const response = await provider.complete('ABC-123', '');
    assert.match(response.text, /ticket ABC-123/);
  });

  it('tracks token usage', async () => {
    const response = await provider.complete('status', '');
    assert.ok(response.usage.promptTokens > 0);
    assert.ok(response.usage.completionTokens > 0);
    assert.equal(response.usage.totalTokens, response.usage.promptTokens + response.usage.completionTokens);
  });

  it('records latency', async () => {
    const response = await provider.complete('status', '');
    assert.ok(response.latencyMs >= 0);
  });
});
