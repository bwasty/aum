import { invoke } from '@tauri-apps/api/core';

type ApprovalId = string | number;

type Action =
  | { kind: 'prompt'; text: string; agent: string }
  | { kind: 'approve'; id: ApprovalId; answer: string }
  | { kind: 'interrupt' }
  | { kind: 'select'; agent: string }
  | { kind: 'poll' };

interface Entry {
  label: string;
  text: string;
}

interface Snapshot {
  agent: string;
  cwd: string;
  model: string;
  active: boolean;
  approval: { id: ApprovalId; details: string } | null;
  entries: Entry[];
}

export function initHarness(onTurnEnd: () => void): void {
  const elements = {
    agent: document.querySelector<HTMLSelectElement>('#harness-agent')!,
    form: document.querySelector<HTMLFormElement>('#harness-form')!,
    prompt: document.querySelector<HTMLInputElement>('#harness-prompt')!,
    send: document.querySelector<HTMLButtonElement>('#harness-send')!,
    interrupt: document.querySelector<HTMLButtonElement>('#harness-interrupt')!,
    status: document.querySelector<HTMLElement>('#harness-status')!,
    error: document.querySelector<HTMLElement>('#harness-error')!,
    entries: document.querySelector<HTMLElement>('#harness-entries')!,
    approval: document.querySelector<HTMLElement>('#harness-approval')!,
    details: document.querySelector<HTMLElement>('#harness-approval-details')!,
    decisions: [...document.querySelectorAll<HTMLButtonElement>('#harness-approval button')],
  };
  const rendered: { text: HTMLElement; title: HTMLElement; lastText?: string }[] = [];
  let snapshot: Snapshot | null = null;
  let timer: ReturnType<typeof setTimeout>;
  let busy = false;
  let polling: Promise<boolean> | null = null;

  function controls(): void {
    elements.agent.disabled = busy || !!snapshot?.active;
    elements.prompt.disabled = busy || !!snapshot?.active;
    elements.send.disabled = elements.prompt.disabled;
    elements.interrupt.disabled = busy || !snapshot?.active;
    for (const button of elements.decisions) {
      button.disabled = busy || !snapshot?.approval;
    }
  }

  function render(next: Snapshot): void {
    const switched = snapshot?.agent !== next.agent;
    if (switched) {
      rendered.length = 0;
      elements.entries.replaceChildren();
    }
    if ([...elements.agent.options].some(option => option.value === next.agent)) {
      elements.agent.value = next.agent;
    }
    const nearBottom = elements.entries.scrollHeight - elements.entries.scrollTop -
      elements.entries.clientHeight < 28;
    for (const [index, entry] of next.entries.entries()) {
      if (!rendered[index]) {
        const tool = entry.label === 'tool';
        const row = document.createElement(tool ? 'details' : 'article');
        const title = document.createElement(tool ? 'summary' : 'strong');
        const text = document.createElement('div');
        row.append(title, text);
        elements.entries.append(row);
        rendered[index] = { text, title };
      }
      const node = rendered[index];
      if (node.lastText !== entry.text) {
        node.title.textContent = entry.label === 'tool'
          ? entry.text.split('\n')[0] || 'Tool call'
          : entry.label;
        node.text.textContent = entry.text;
        node.lastText = entry.text;
      }
    }
    if (nearBottom) elements.entries.scrollTop = elements.entries.scrollHeight;
    elements.approval.hidden = !next.approval;
    elements.details.textContent = next.approval?.details ?? '';
    elements.status.title = next.cwd;
    const phase = next.approval ? 'Approval required' : next.active ? 'Running' : 'Idle';
    elements.status.textContent = next.model === 'default' ? phase : `${phase} · ${next.model}`;
    const ended = snapshot?.active && !next.active;
    snapshot = next;
    if (ended || switched) onTurnEnd();
  }

  // Serialise IPC so a reply from an older poll cannot overwrite an approval action.
  async function update(action: Action): Promise<boolean> {
    if (action.kind !== 'poll' && polling) await polling;
    if (busy) return false;
    clearTimeout(timer);
    busy = true;
    if (action.kind !== 'poll') elements.error.hidden = true;
    if (action.kind !== 'poll' || !snapshot) controls();
    try {
      const next = await invoke<Snapshot | null>('update_harness', { action });
      if (next) render(next);
      return true;
    } catch (error) {
      elements.error.textContent = String(error);
      elements.error.hidden = false;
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

  elements.agent.addEventListener('change', async () => {
    if (!await update({ kind: 'select', agent: elements.agent.value })) {
      elements.agent.value = snapshot?.agent ?? 'codex';
    }
  });
  elements.form.addEventListener('submit', async event => {
    event.preventDefault();
    const text = elements.prompt.value.trim();
    if (text && await update({ kind: 'prompt', text, agent: elements.agent.value })) elements.prompt.value = '';
  });
  elements.interrupt.addEventListener('click', () => void update({ kind: 'interrupt' }));
  for (const button of elements.decisions) {
    button.addEventListener('click', () => {
      const approval = snapshot?.approval;
      const answer = button.dataset.answer;
      if (approval && answer) void update({ kind: 'approve', id: approval.id, answer });
    });
  }
  controls();
  void update({ kind: 'poll' });
}
