export interface CompletionState {
  knownWords: string[];
  prefix: string;
  matches: string[];
  selectedIndex: number;
}

export function createCompletionState(): CompletionState {
  return {
    knownWords: [],
    prefix: '',
    matches: [],
    selectedIndex: -1,
  };
}

export function setKnownWords(state: CompletionState, words: string[]): void {
  state.knownWords = words;
}

export function updateCompletions(state: CompletionState, input: string): void {
  const trimmed = input.trim();
  if (trimmed === '' || trimmed.includes(' ')) {
    state.prefix = '';
    state.matches = [];
    state.selectedIndex = -1;
    return;
  }

  state.prefix = trimmed;
  state.matches = filterCompletions(state.knownWords, trimmed);
  state.selectedIndex = state.matches.length > 0 ? 0 : -1;
}

export function filterCompletions(words: string[], prefix: string): string[] {
  if (!prefix) return [];
  
  const lowerPrefix = prefix.toLowerCase();
  
  const exactMatches = words.filter(w => 
    w.startsWith(prefix) || (w.toLowerCase() === lowerPrefix && w === prefix)
  );
  
  const caseInsensitiveMatches = words.filter(w =>
    w.toLowerCase().startsWith(lowerPrefix) && !exactMatches.includes(w)
  );
  
  return [...exactMatches, ...caseInsensitiveMatches].slice(0, 20);
}

export function selectNext(state: CompletionState): void {
  if (state.matches.length === 0) return;
  state.selectedIndex = (state.selectedIndex + 1) % state.matches.length;
}

export function selectPrevious(state: CompletionState): void {
  if (state.matches.length === 0) return;
  state.selectedIndex = state.selectedIndex <= 0 
    ? state.matches.length - 1 
    : state.selectedIndex - 1;
}

export function getSelected(state: CompletionState): string | null {
  if (state.selectedIndex < 0 || state.selectedIndex >= state.matches.length) {
    return null;
  }
  return state.matches[state.selectedIndex];
}

export function clearCompletions(state: CompletionState): void {
  state.prefix = '';
  state.matches = [];
  state.selectedIndex = -1;
}

export function isApprovalMark(input: string): boolean {
  const trimmed = input.trim();
  return trimmed === '.' || trimmed === '..' || trimmed === '...';
}

export function parseFirstWord(input: string): string {
  return input.trim().split(/\s+/)[0] || '';
}
