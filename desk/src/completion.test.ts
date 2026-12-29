import { describe, it, expect, beforeEach } from 'vitest';
import {
  createCompletionState,
  setKnownWords,
  updateCompletions,
  filterCompletions,
  selectNext,
  selectPrevious,
  getSelected,
  clearCompletions,
  isApprovalMark,
  parseFirstWord,
  type CompletionState,
} from './completion';

describe('completion', () => {
  describe('filterCompletions', () => {
    const words = ['summary', 'SUMMARY', 'status', 'STATUS', 'def', 'DEF', 'MORE', 'more', 'NEXT', 'TOP'];

    it('returns empty array for empty prefix', () => {
      expect(filterCompletions(words, '')).toEqual([]);
    });

    it('filters by exact case-sensitive prefix first', () => {
      const result = filterCompletions(words, 'sum');
      expect(result[0]).toBe('summary');
    });

    it('includes case-insensitive matches after exact matches', () => {
      const result = filterCompletions(words, 'SUM');
      expect(result).toContain('SUMMARY');
    });

    it('handles single character prefix', () => {
      const result = filterCompletions(words, 's');
      expect(result).toContain('summary');
      expect(result).toContain('status');
    });

    it('limits results to 20 items', () => {
      const manyWords = Array.from({ length: 50 }, (_, i) => `word${i}`);
      const result = filterCompletions(manyWords, 'word');
      expect(result.length).toBeLessThanOrEqual(20);
    });
  });

  describe('CompletionState', () => {
    let state: CompletionState;

    beforeEach(() => {
      state = createCompletionState();
      setKnownWords(state, ['summary', 'SUMMARY', 'status', 'STATUS', 'def', 'DEF', 'MORE', 'NEXT', 'TOP']);
    });

    it('creates empty state', () => {
      const newState = createCompletionState();
      expect(newState.knownWords).toEqual([]);
      expect(newState.matches).toEqual([]);
      expect(newState.selectedIndex).toBe(-1);
    });

    it('updates completions on input', () => {
      updateCompletions(state, 'sum');
      expect(state.matches).toContain('summary');
      expect(state.selectedIndex).toBe(0);
    });

    it('clears completions for multi-word input', () => {
      updateCompletions(state, 'def WORD');
      expect(state.matches).toEqual([]);
    });

    it('clears completions for empty input', () => {
      updateCompletions(state, 'sum');
      updateCompletions(state, '');
      expect(state.matches).toEqual([]);
    });

    it('selects next completion', () => {
      updateCompletions(state, 's');
      expect(state.selectedIndex).toBe(0);
      selectNext(state);
      expect(state.selectedIndex).toBe(1);
      selectNext(state);
      expect(state.selectedIndex).toBe(2 % state.matches.length);
    });

    it('wraps around when selecting next', () => {
      updateCompletions(state, 'sum');
      const count = state.matches.length;
      for (let i = 0; i < count; i++) {
        selectNext(state);
      }
      expect(state.selectedIndex).toBe(0);
    });

    it('selects previous completion', () => {
      updateCompletions(state, 's');
      selectPrevious(state);
      expect(state.selectedIndex).toBe(state.matches.length - 1);
    });

    it('gets selected completion', () => {
      updateCompletions(state, 'sum');
      const selected = getSelected(state);
      expect(selected).toBe('summary');
    });

    it('returns null when nothing selected', () => {
      const selected = getSelected(state);
      expect(selected).toBeNull();
    });

    it('clears completions', () => {
      updateCompletions(state, 'sum');
      clearCompletions(state);
      expect(state.matches).toEqual([]);
      expect(state.selectedIndex).toBe(-1);
    });
  });

  describe('isApprovalMark', () => {
    it('recognizes single dot', () => {
      expect(isApprovalMark('.')).toBe(true);
      expect(isApprovalMark(' . ')).toBe(true);
    });

    it('recognizes double dot', () => {
      expect(isApprovalMark('..')).toBe(true);
      expect(isApprovalMark(' .. ')).toBe(true);
    });

    it('recognizes triple dot', () => {
      expect(isApprovalMark('...')).toBe(true);
      expect(isApprovalMark(' ... ')).toBe(true);
    });

    it('rejects other inputs', () => {
      expect(isApprovalMark('....')).toBe(false);
      expect(isApprovalMark('summary')).toBe(false);
      expect(isApprovalMark('')).toBe(false);
      expect(isApprovalMark('. .')).toBe(false);
    });
  });

  describe('parseFirstWord', () => {
    it('extracts first word', () => {
      expect(parseFirstWord('def WORD')).toBe('def');
      expect(parseFirstWord('summary')).toBe('summary');
      expect(parseFirstWord('  NEXT  ')).toBe('NEXT');
    });

    it('handles empty input', () => {
      expect(parseFirstWord('')).toBe('');
      expect(parseFirstWord('   ')).toBe('');
    });
  });
});
