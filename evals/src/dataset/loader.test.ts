/**
 * Tests for dataset loader
 */

import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { loadCases, loadCasesByTag, loadCasesByPattern } from './loader.js';

describe('DatasetLoader', () => {
  it('loads all cases from YAML', () => {
    const cases = loadCases();
    assert.ok(cases.length >= 25, `Expected at least 25 cases, got ${cases.length}`);
  });

  it('cases have required fields', () => {
    const cases = loadCases();
    for (const c of cases) {
      assert.ok(c.id, `Case missing id`);
      assert.ok(c.suite === 'cli' || c.suite === 'model', `Case ${c.id} needs a suite`);
      assert.ok('input' in c, `Case ${c.id} missing input`);
      assert.ok(c.expected, `Case ${c.id} missing expected`);
      assert.ok(c.expected.action, `Case ${c.id} missing expected.action`);
    }
  });

  it('preserves the ticket marker in equivalent stage actions', () => {
    const [stage] = loadCasesByPattern('stage.groom-pipe');
    assert.deepEqual(stage.expected.alternatives, ['groom #12', 'groom: #12']);
  });

  it('loads cases by tag', () => {
    const safetyCases = loadCasesByTag('safety');
    assert.ok(safetyCases.length > 0, 'Should have safety-tagged cases');
    for (const c of safetyCases) {
      assert.ok(c.tags?.includes('safety'), `Case ${c.id} should have safety tag`);
    }
  });

  it('loads cases by pattern', () => {
    const coreCases = loadCasesByPattern('core.*');
    assert.ok(coreCases.length > 0, 'Should have core.* cases');
    for (const c of coreCases) {
      assert.ok(c.id.startsWith('core.'), `Case ${c.id} should start with core.`);
    }
  });

  it('pattern matching supports wildcards', () => {
    const defCases = loadCasesByPattern('def.*');
    assert.ok(defCases.length > 0, 'Should have def.* cases');
  });

  it('handles no matches gracefully', () => {
    const noCases = loadCasesByPattern('nonexistent.*');
    assert.equal(noCases.length, 0);
  });
});
