import { invoke } from '@tauri-apps/api/core';
import { insertMark, parseInput, type Mark } from './modifiers';

type ApprovalId = string | number;
type Mode = 'auto' | 'ask';

type Action =
  | { kind: 'new'; agent: string; mode: Mode }
  | { kind: 'prompt'; text: string; display?: string }
  | { kind: 'local'; text: string }
  | { kind: 'preview'; text: string; output: string }
  | { kind: 'approve'; id: ApprovalId; answer: '.' | 'n' }
  | { kind: 'interrupt' | 'poll' };

interface Entry {
  label: string;
  text: string;
}

interface Snapshot {
  id: string;
  agent: string;
  cwd: string;
  mode: Mode | null;
  model: string;
  active: boolean;
  approval: { id: ApprovalId; details: string } | null;
  entries: Entry[];
}

interface Summary {
  id: string;
  agent: string;
  title: string;
  timestamp_ms: number;
}

const labels: Record<string, string> = {
  you: 'You', codex: 'Codex', grok: 'Grok', claw: 'Claw (Alethe)', aum: 'AUM', approval: 'Approval',
};
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
const el = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;

export function initHarness(onChange: () => void): void {
  const agent = el<HTMLSelectElement>('harness-agent');
  const mode = el<HTMLSelectElement>('harness-mode');
  const prompt = el<HTMLInputElement>('harness-prompt');
  const send = el<HTMLButtonElement>('harness-send');
  const interrupt = el<HTMLButtonElement>('harness-interrupt');
  const newSession = el<HTMLButtonElement>('new-session');
  const returnToLive = el<HTMLButtonElement>('return-to-live');
  const form = el<HTMLFormElement>('harness-form');
  const bar = el('modifier-bar');
  const toggleModifiers = el<HTMLButtonElement>('toggle-modifiers');
  const modifierButtons = [...bar.querySelectorAll<HTMLButtonElement>('button[data-mark]')];
  let modifiersHidden = localStorage.getItem('desk.modifiersHidden') === 'true';
  const approvalPanel = el('harness-approval');
  const approve = approvalPanel.querySelector<HTMLButtonElement>('[data-answer="."]')!;
  const decline = approvalPanel.querySelector<HTMLButtonElement>('[data-answer="n"]')!;
  const entries = el('harness-entries');
  const scroll = el('conversation-scroll');
  const error = el('harness-error');
  const status = el('harness-status');
  const sessionList = el('session-list');
  const historyMessage = el('history-message');
  const rendered: { title: HTMLElement; text: HTMLElement; lastText?: string }[] = [];
  let snapshot: Snapshot | null = null;
  let archive: { summary: Summary; entries: Entry[] } | null = null;
  let viewId: string | undefined;
  let archiveRead = 0;
  let listRead = 0;
  let busy = false;
  let savedDraft = '';
  let timer: ReturnType<typeof setTimeout>;
  let polling: Promise<boolean> | null = null;

  function report(message: unknown): void {
    error.textContent = String(message);
    error.hidden = false;
  }

  function controls(): void {
    const active = !!snapshot?.active;
    agent.disabled = mode.disabled = newSession.disabled = busy || active;
    const waiting = !!snapshot?.approval;
    const editingBlocked = (busy && !polling) || !snapshot || (active && !waiting);
    prompt.disabled = editingBlocked;
    prompt.placeholder = waiting ? 'Enter . to approve once' : 'Message or ; AUM command';
    const input = waiting ? prompt.value.trim() : '';
    send.disabled = editingBlocked || (waiting && input !== '.');
    for (const button of modifierButtons) {
      button.disabled = editingBlocked || ((button.dataset.mark === '.') !== waiting);
    }
    mode.hidden = agent.value === 'claw';
    form.hidden = !!archive;
    returnToLive.hidden = !archive;
    interrupt.hidden = !active;
    interrupt.disabled = busy;
    approve.disabled = decline.disabled = busy || !!archive || !snapshot?.approval;
  }

  function render(): void {
    const next = archive?.entries ?? snapshot?.entries ?? [];
    const id = archive?.summary.id ?? snapshot?.id;
    const switched = id !== viewId || next.length < rendered.length;
    const nearBottom = scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 28;
    if (switched) {
      entries.replaceChildren();
      rendered.length = 0;
      viewId = id;
    }
    for (const [index, entry] of next.entries()) {
      if (!rendered[index]) {
        const tool = entry.label === 'tool';
        const row = document.createElement(tool ? 'details' : 'article');
        row.dataset.role = entry.label;
        const title = document.createElement(tool ? 'summary' : 'strong');
        const text = document.createElement('div');
        row.append(title, text);
        entries.append(row);
        rendered[index] = { text, title };
      }
      const node = rendered[index];
      if (node.lastText !== entry.text) {
        node.title.textContent = entry.label === 'tool'
          ? entry.text.split('\n')[0] || 'Tool call'
          : labels[entry.label] ?? entry.label;
        node.text.textContent = entry.text;
        node.lastText = entry.text;
      }
    }
    if (switched || nearBottom) scroll.scrollTop = archive && switched ? 0 : scroll.scrollHeight;
    el('conversation-empty').hidden = next.length > 0 || !!archive;
    el('conversation-title').textContent = archive?.summary.title ?? 'Conversation';
    approvalPanel.hidden = !!archive || !snapshot?.approval;
    el('harness-approval-details').textContent = archive ? '' : snapshot?.approval?.details ?? '';
    const phase = snapshot?.approval ? 'Approval required' : snapshot?.active ? 'Running' : 'Idle';
    status.textContent = archive ? 'Read-only' : phase;
    status.title = archive ? '' : snapshot?.model ?? '';
    for (const button of sessionList.querySelectorAll('button')) {
      button.setAttribute('aria-current', String(button.dataset.session === id));
    }
  }

  async function loadArchive(summary: Summary): Promise<void> {
    const request = ++archiveRead;
    error.hidden = true;
    try {
      const archivedEntries = await invoke<Entry[]>('read_session', { id: summary.id });
      if (archiveRead !== request) return;
      archive = { summary, entries: archivedEntries };
      if (el('toggle-tools').getAttribute('aria-pressed') === 'true') el('toggle-tools').click();
      render();
      controls();
    } catch (reason) {
      if (archiveRead === request) report(reason);
    }
  }

  async function refreshHistory(): Promise<void> {
    const request = ++listRead;
    try {
      const summaries = await invoke<Summary[]>('list_sessions');
      if (listRead !== request) return;
      historyMessage.textContent = summaries.length ? '' : 'Sessions will appear here after your first message.';
      sessionList.replaceChildren(...summaries.map(summary => {
        const item = document.createElement('li');
        const button = document.createElement('button');
        const title = document.createElement('span');
        const meta = document.createElement('small');
        button.type = 'button';
        button.dataset.session = summary.id;
        button.setAttribute('aria-current', String(summary.id === viewId));
        button.title = summary.title;
        title.textContent = summary.title;
        meta.textContent = `${labels[summary.agent] ?? summary.agent} · ${dateFormat.format(summary.timestamp_ms)}`;
        button.append(title, meta);
        button.addEventListener('click', () => {
          if (summary.id === snapshot?.id) showLive();
          else void loadArchive(summary);
        });
        item.append(button);
        return item;
      }));
    } catch (reason) {
      if (listRead === request) historyMessage.textContent = String(reason);
    }
  }

  function showLive(): void {
    archiveRead++;
    archive = null;
    if (el('toggle-tools').getAttribute('aria-pressed') === 'true') el('toggle-tools').click();
    render();
    controls();
    prompt.focus();
  }

  // Serialise IPC so a reply from an older poll cannot overwrite an approval action.
  async function update(action: Action): Promise<boolean> {
    if (action.kind !== 'poll' && polling) await polling;
    if (busy) return false;
    clearTimeout(timer);
    busy = true;
    if (action.kind !== 'poll') {
      error.hidden = true;
      controls();
    }
    try {
      const next = await invoke<Snapshot | null>('update_harness', { action });
      if (next) {
        const ended = snapshot?.active && !next.active;
        const previousApproval = snapshot?.approval?.id;
        const nextApproval = next.approval?.id;
        if (previousApproval !== nextApproval) {
          if (previousApproval === undefined) savedDraft = prompt.value;
          prompt.value = nextApproval === undefined ? savedDraft : '';
        }
        snapshot = next;
        const folder = el('project-folder');
        folder.textContent = next.cwd.split(/[\\/]/).filter(Boolean).at(-1) ?? next.cwd;
        folder.title = next.cwd;
        render();
        if (next.approval && previousApproval === undefined && !archive && !el('harness-pane').hidden) {
          approve.disabled = false;
          approve.focus();
        }
        if (ended || action.kind === 'local' || action.kind === 'new') onChange();
      }
      if (action.kind === 'prompt' || action.kind === 'local' || action.kind === 'preview' || action.kind === 'new') {
        void refreshHistory();
      }
      return true;
    } catch (reason) {
      report(reason);
      return false;
    } finally {
      busy = false;
      controls();
      if (snapshot?.active) {
        timer = setTimeout(() => {
          polling = update({ kind: 'poll' });
          void polling.finally(() => { polling = null; });
        }, 75);
      }
    }
  }

  async function startSession(): Promise<void> {
    const chosenAgent = agent.value;
    const chosenMode = mode.value === 'ask' ? 'ask' : 'auto';
    if (await update({ kind: 'new', agent: chosenAgent, mode: chosenMode })) {
      localStorage.setItem('desk.agent', chosenAgent);
      localStorage.setItem(`desk.mode.${chosenAgent}`, chosenMode);
      showLive();
    } else if (snapshot) {
      agent.value = snapshot.agent;
      mode.value = snapshot.mode ?? 'auto';
    }
  }

  function decide(answer: '.' | 'n'): void {
    if ((!busy || polling) && !archive && snapshot?.approval) {
      void update({ kind: 'approve', id: snapshot.approval.id, answer });
    }
  }

  agent.addEventListener('change', () => {
    mode.value = localStorage.getItem(`desk.mode.${agent.value}`) === 'ask' ? 'ask' : 'auto';
    void startSession();
  });
  mode.addEventListener('change', () => void startSession());
  newSession.addEventListener('click', () => void startSession());
  returnToLive.addEventListener('click', showLive);

  function showModifiers(): void {
    bar.hidden = modifiersHidden;
    toggleModifiers.textContent = modifiersHidden ? 'Show modifiers' : 'Hide modifiers';
    toggleModifiers.setAttribute('aria-expanded', String(!modifiersHidden));
  }

  toggleModifiers.addEventListener('click', () => {
    modifiersHidden = !modifiersHidden;
    localStorage.setItem('desk.modifiersHidden', String(modifiersHidden));
    showModifiers();
  });
  for (const button of modifierButtons) {
    button.addEventListener('click', event => {
      prompt.value = insertMark(prompt.value, button.dataset.mark as Mark, event.shiftKey);
      controls();
      prompt.focus();
    });
  }
  showModifiers();

  prompt.addEventListener('input', controls);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (archive || prompt.disabled || send.disabled) return;
    const draft = prompt.value;
    const input = parseInput(draft, !!snapshot?.approval);
    if (input.kind === 'empty') return;
    if (input.kind === 'approval') {
      decide('.');
      return;
    }
    prompt.value = '';
    if (!await update(input)) {
      if (snapshot?.approval) savedDraft = draft;
      else prompt.value = draft;
    }
    if (!snapshot?.active) prompt.focus();
  });
  interrupt.addEventListener('click', () => void update({ kind: 'interrupt' }));
  approve.addEventListener('click', () => decide('.'));
  decline.addEventListener('click', () => decide('n'));
  document.addEventListener('keydown', event => {
    if (!snapshot?.approval || archive || approvalPanel.hidden || el('harness-pane').hidden ||
        event.repeat || event.isComposing || event.metaKey || event.ctrlKey || event.altKey) return;
    if ((event.key === '.' && event.target !== prompt) || event.key === 'Escape') {
      event.preventDefault();
      decide(event.key === '.' ? '.' : 'n');
    }
  });

  const savedAgent = localStorage.getItem('desk.agent');
  agent.value = savedAgent === 'grok' || savedAgent === 'claw' ? savedAgent : 'codex';
  mode.value = localStorage.getItem(`desk.mode.${agent.value}`) === 'ask' ? 'ask' : 'auto';
  void startSession();
}
