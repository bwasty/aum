import './style.css';
import { initHarness } from './harness';
import { initWorkbench } from './workbench';
import { 
  executeCommand, 
  getHistory, 
  getTasksPreview, 
  getHud, 
  getKnownWords,
  type AumResult,
  type HistoryEntry 
} from './aum';
import { 
  createCompletionState, 
  setKnownWords, 
  updateCompletions, 
  selectNext, 
  selectPrevious, 
  getSelected, 
  clearCompletions,
  type CompletionState 
} from './completion';

const $ = <T extends HTMLElement>(id: string): T => document.getElementById(id) as T;

const outputContent = $<HTMLDivElement>('output-content');
const stageContent = $<HTMLDivElement>('stage-content');
const historyList = $<HTMLUListElement>('history-list');
const commandInput = $<HTMLInputElement>('command-input');
const sendBtn = $<HTMLButtonElement>('send-btn');
const completionsEl = $<HTMLDivElement>('completions');
const hudEl = $<HTMLDivElement>('hud');
const approvalButtons = $<HTMLDivElement>('approval-buttons');
const suggestionEl = $<HTMLDivElement>('suggestion');
const suggestionText = $<HTMLSpanElement>('suggestion-text');
const runSuggestionBtn = $<HTMLButtonElement>('run-suggestion');

const state: {
  completions: CompletionState;
  currentSuggestion: string | null;
  needsApproval: boolean;
} = {
  completions: createCompletionState(),
  currentSuggestion: null,
  needsApproval: false,
};

function escapeHtml(text: string): string {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

function renderOutput(input: string, result: AumResult): void {
  const entry = document.createElement('div');
  entry.className = 'output-entry';
  
  const codeClass = result.code.toLowerCase();
  const lines = result.text.split('\n');
  const firstLine = lines[0];
  const rest = lines.slice(1).join('\n');
  
  entry.innerHTML = `
    <div class="output-input">${escapeHtml(input)}</div>
    <div class="output-result ${codeClass}">
      <span class="output-code">${escapeHtml(firstLine)}</span>${rest ? '\n' + escapeHtml(rest) : ''}
    </div>
  `;
  
  outputContent.appendChild(entry);
  outputContent.scrollTop = outputContent.scrollHeight;
}

function renderHistory(history: HistoryEntry[]): void {
  historyList.innerHTML = '';
  for (const entry of history.slice(-50).reverse()) {
    const li = document.createElement('li');
    li.className = entry.output.code.toLowerCase();
    li.textContent = entry.input;
    li.addEventListener('click', () => {
      commandInput.value = entry.input;
      commandInput.focus();
    });
    historyList.appendChild(li);
  }
}

function renderCompletions(): void {
  const { matches, selectedIndex } = state.completions;
  
  if (matches.length === 0) {
    completionsEl.classList.add('hidden');
    return;
  }
  
  completionsEl.classList.remove('hidden');
  completionsEl.innerHTML = '';
  
  for (let i = 0; i < matches.length; i++) {
    const item = document.createElement('div');
    item.className = 'completion-item' + (i === selectedIndex ? ' selected' : '');
    item.textContent = matches[i];
    item.addEventListener('click', () => {
      commandInput.value = matches[i];
      clearCompletions(state.completions);
      renderCompletions();
      commandInput.focus();
    });
    completionsEl.appendChild(item);
  }
}

function updateSuggestion(suggestion: string | null): void {
  state.currentSuggestion = suggestion;
  
  if (suggestion) {
    suggestionText.textContent = suggestion;
    suggestionEl.classList.remove('hidden');
  } else {
    suggestionEl.classList.add('hidden');
  }
}

function checkApprovalNeeded(text: string): boolean {
  return text.includes('Public: please confirm in words') || 
         text.includes('⏎ y') ||
         text.includes('confirm');
}

function updateApprovalButtons(result: AumResult): void {
  state.needsApproval = checkApprovalNeeded(result.text);
  
  if (state.needsApproval || state.currentSuggestion) {
    approvalButtons.classList.remove('hidden');
  } else {
    approvalButtons.classList.add('hidden');
  }
}

async function sendCommand(line: string): Promise<void> {
  const trimmed = line.trim();
  if (!trimmed) return;
  
  commandInput.value = '';
  clearCompletions(state.completions);
  renderCompletions();
  
  try {
    const result = await executeCommand(trimmed);
    renderOutput(trimmed, result);
    updateSuggestion(result.suggestion);
    updateApprovalButtons(result);
    
    const history = await getHistory();
    renderHistory(history);
    
    if (trimmed.toLowerCase().startsWith('task') || 
        trimmed === 't' || trimmed === 'T' || 
        trimmed === 'TOP' || trimmed === 'NEXT') {
      await refreshStage();
    }
  } catch (error) {
    renderOutput(trimmed, {
      code: 'FAIL',
      text: `FAIL · error · ${error}`,
      suggestion: null,
    });
  }
}

async function refreshStage(): Promise<void> {
  try {
    const tasks = await getTasksPreview();
    stageContent.textContent = tasks;
  } catch {
    stageContent.textContent = '';
  }
}

async function refreshHud(): Promise<void> {
  try {
    const hud = await getHud();
    hudEl.textContent = hud;
  } catch {
    hudEl.textContent = '';
  }
}

async function init(): Promise<void> {
  try {
    const [words, history] = await Promise.all([
      getKnownWords(),
      getHistory(),
    ]);
    
    setKnownWords(state.completions, words);
    renderHistory(history);
    
    for (const entry of history) {
      renderOutput(entry.input, entry.output);
    }
    
    await refreshStage();
    await refreshHud();
  } catch (error) {
    console.error('Init error:', error);
    stageContent.textContent = 'Error loading AUM backend';
  }
  
  commandInput.focus();
}

commandInput.addEventListener('input', () => {
  updateCompletions(state.completions, commandInput.value);
  renderCompletions();
});

commandInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    const selected = getSelected(state.completions);
    if (selected && state.completions.matches.length > 0) {
      commandInput.value = selected;
      clearCompletions(state.completions);
      renderCompletions();
    } else {
      const value = commandInput.value.trim();
      if (value === '' && state.currentSuggestion) {
        sendCommand(state.currentSuggestion);
      } else {
        sendCommand(commandInput.value);
      }
    }
    e.preventDefault();
  } else if (e.key === 'Tab') {
    e.preventDefault();
    const selected = getSelected(state.completions);
    if (selected) {
      commandInput.value = selected;
      clearCompletions(state.completions);
      renderCompletions();
    }
  } else if (e.key === 'ArrowDown') {
    if (state.completions.matches.length > 0) {
      e.preventDefault();
      selectNext(state.completions);
      renderCompletions();
    }
  } else if (e.key === 'ArrowUp') {
    if (state.completions.matches.length > 0) {
      e.preventDefault();
      selectPrevious(state.completions);
      renderCompletions();
    }
  } else if (e.key === 'Escape') {
    clearCompletions(state.completions);
    renderCompletions();
  }
});

sendBtn.addEventListener('click', () => {
  sendCommand(commandInput.value);
});

document.querySelectorAll('.approve-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    const mark = (btn as HTMLButtonElement).dataset.mark;
    if (mark) {
      sendCommand(mark);
    }
  });
});

runSuggestionBtn.addEventListener('click', () => {
  if (state.currentSuggestion) {
    sendCommand(state.currentSuggestion);
  }
});

setInterval(refreshHud, 60000);
const refreshTrace = initWorkbench();
initHarness(() => {
  refreshStage();
  refreshTrace();
});

init();
