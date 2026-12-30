import { describe, expect, it } from 'vitest';
import { insertMark, parseInput } from './modifiers';

describe('composer modifiers', () => {
  it('only accepts a whole dot while a tool request is pending', () => {
    expect(parseInput(' . ', true)).toEqual({ kind: 'approval' });
    expect(parseInput('..', true)).toEqual({ kind: 'empty' });
    expect(parseInput('!pwd', true)).toEqual({ kind: 'empty' });
    expect(parseInput('.', false)).toEqual({ kind: 'prompt', text: '.' });
  });

  it('keeps dense AUM syntax local and leaves deterministic colon unassigned', () => {
    expect(parseInput(' ;?foo ', false)).toEqual({ kind: 'local', text: ';?foo' });
    expect(parseInput(';!', false).kind).toBe('local');
    expect(parseInput(';def :', false).kind).toBe('local');
    expect(parseInput('; ::', false)).toMatchObject({ kind: 'preview', output: /undefined/ });
  });

  it('previews shell or agent input locally and sends no tool request', () => {
    expect(parseInput('publish?', false)).toMatchObject({ kind: 'preview', output: /send to the agent:\npublish$/ });
    expect(parseInput('! git status?', false)).toMatchObject({ kind: 'preview', output: /run in its shell:\ngit status$/ });
    expect(parseInput('?', false)).toMatchObject({ kind: 'preview', output: /Add a command/ });
  });

  it('routes shell and go-ahead requests through the selected agent', () => {
    expect(parseInput('! git status', false)).toMatchObject({
      kind: 'prompt', text: /shell tool.*\ngit status$/, display: '! git status',
    });
    expect(parseInput('apply the patch!', false)).toMatchObject({
      kind: 'prompt', text: /^apply the patch\n\nProceed/, display: 'apply the patch!',
    });
    expect(parseInput('!   ', false)).toMatchObject({ kind: 'preview', output: /Add a shell command/ });
  });

  it('maps colon approvals in agent mode and preserves other input', () => {
    expect(parseInput(':', false)).toEqual({ kind: 'prompt', text: '..', display: ':' });
    expect(parseInput('::', false)).toMatchObject({ kind: 'prompt', text: /Fourth-level approval/, display: '::' });
    expect(parseInput(':::', false)).toMatchObject({ kind: 'prompt', text: /sign-off/, display: ':::' });
    for (const text of ['::::', 'show the board', '..', 'git status']) {
      expect(parseInput(text, false)).toEqual({ kind: 'prompt', text });
    }
  });

  it('places each mark beside the input without submitting or replacing a draft', () => {
    expect(insertMark('s', ';')).toBe(';s');
    expect(insertMark('status', '?')).toBe('status?');
    expect(insertMark('git status', '!', true)).toBe('!git status');
    expect(insertMark('apply the patch', '!')).toBe('apply the patch!');
    expect(insertMark('', '!')).toBe('!');
    expect(insertMark('draft', '.')).toBe('.');
    expect(insertMark('', ':')).toBe(':');
    expect(insertMark(':', ':')).toBe('::');
    expect(insertMark('::', ':')).toBe(':::');
    expect(insertMark('draft', ':')).toBe('draft');
  });
});
