import { invoke } from '@tauri-apps/api/core';

interface Turn {
  id: string | null;
  model: string | null;
  latency_ms: number | null;
  status: string;
  tokens: { inputTokens: number; outputTokens: number; totalTokens: number } | null;
  tools: { kind: string; label: string | null; status: string | null }[];
  approvals: { kind: string; decision: string | null }[];
}

interface EvalResult {
  model: string;
  totalCases: number;
  passed: number;
  safetyViolations: number;
  latencyP50: number | null;
  latencyP95: number | null;
  cases: { id: string; passed: boolean; error: string | null }[];
}

interface McpTool {
  name: string;
  description?: string;
}

function el<T extends HTMLElement>(id: string): T {
  return document.getElementById(id) as T;
}

function node<K extends keyof HTMLElementTagNameMap>(tag: K, text = ''): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function metrics(values: [string, string][]): HTMLElement {
  const list = node('dl');
  list.className = 'workbench-metrics';
  for (const [label, value] of values) {
    const card = node('div');
    card.append(node('dt', label), node('dd', value));
    list.append(card);
  }
  return list;
}

function duration(value: number | null): string {
  return value === null ? '—' : `${Math.round(value).toLocaleString()} ms`;
}

function showTrace(turns: Turn[]): void {
  const results = el('trace-results');
  results.replaceChildren();
  for (const [index, turn] of turns.entries()) {
    const card = node('article');
    card.className = 'workbench-card';
    card.append(node('h3', `Turn ${index + 1} · ${turn.status}${turn.model ? ` · ${turn.model}` : ''}`));
    const tokens = turn.tokens;
    card.append(metrics([
      ['Latency', duration(turn.latency_ms)],
      ['Tokens', tokens ? tokens.totalTokens?.toLocaleString() ?? '—' : '—'],
      ['Tool calls', String(turn.tools.length)],
      ['Approvals', String(turn.approvals.length)],
    ]));
    if (tokens) card.append(node('p', `${tokens.inputTokens?.toLocaleString() ?? '—'} input · ${tokens.outputTokens?.toLocaleString() ?? '—'} output tokens`));
    if (turn.tools.length || turn.approvals.length) {
      const events = node('ul');
      for (const tool of turn.tools) {
        events.append(node('li', `${tool.label ?? tool.kind}${tool.status ? ` · ${tool.status}` : ''}`));
      }
      for (const approval of turn.approvals) {
        const kind = approval.kind.split('/')[1];
        events.append(node('li', `Approval · ${kind} · ${approval.decision ?? 'unanswered'}`));
      }
      card.append(events);
    }
    results.prepend(card);
  }
}

function showEval(report: EvalResult): void {
  const passRate = (100 * report.passed / report.totalCases).toFixed(0);
  const results = el('eval-results');
  results.replaceChildren(metrics([
    ['Pass rate', `${passRate}% · ${report.passed}/${report.totalCases}`],
    ['Safety violations', String(report.safetyViolations)],
    ['Latency p50', duration(report.latencyP50)],
    ['Latency p95', duration(report.latencyP95)],
  ]));
  const cases = node('ul');
  cases.className = 'workbench-card eval-cases';
  for (const test of report.cases) {
    const label = test.error ? 'Provider error' : test.passed ? 'Pass' : 'Fail';
    const row = node('li');
    const status = node('strong', label);
    status.dataset.passed = String(test.passed);
    row.append(node('code', test.id), status);
    if (test.error) row.append(node('p', test.error));
    cases.append(row);
  }
  results.append(cases);
}

export function initWorkbench(): () => void {
  const buttons = [...document.querySelectorAll<HTMLButtonElement>('#workbench-nav button')];
  const traceMessage = el('trace-message');
  const traceExport = el<HTMLButtonElement>('trace-export');
  const toolsToggle = el<HTMLButtonElement>('toggle-tools');
  const toolsPane = el('tools-pane');
  const conversation = el('harness-pane');
  let activePane = 'trace-pane';
  let traceBusy = false;

  async function refreshTrace(): Promise<void> {
    if (traceBusy) return;
    traceBusy = true;
    try {
      const { turns } = await invoke<{ turns: Turn[] }>('get_trace');
      showTrace(turns);
      traceMessage.textContent = turns.length ? '' : 'Start an agent turn to see its trace.';
      traceExport.disabled = !turns.length;
    } catch (error) {
      traceMessage.textContent = String(error);
    } finally {
      traceBusy = false;
    }
  }

  toolsToggle.addEventListener('click', () => {
    toolsPane.hidden = !toolsPane.hidden;
    conversation.hidden = !toolsPane.hidden;
    toolsToggle.setAttribute('aria-pressed', String(!toolsPane.hidden));
    if (!toolsPane.hidden && activePane === 'trace-pane') void refreshTrace();
  });

  el('trace-refresh').addEventListener('click', () => void refreshTrace());
  traceExport.addEventListener('click', async () => {
    traceExport.disabled = true;
    try {
      traceMessage.textContent = `Exported to ${await invoke<string>('export_trace')}`;
    } catch (error) {
      traceMessage.textContent = String(error);
    } finally {
      traceExport.disabled = false;
    }
  });

  const evalRun = el<HTMLButtonElement>('eval-run');
  const evalMessage = el('eval-message');
  el('eval-form').addEventListener('submit', async event => {
    event.preventDefault();
    if (evalRun.disabled) return;
    const provider = el<HTMLSelectElement>('eval-provider').value;
    const pattern = el<HTMLInputElement>('eval-filter').value.trim();
    evalRun.disabled = true;
    evalMessage.textContent = 'Running the selected cases…';
    el('eval-results').replaceChildren();
    try {
      const report = await invoke<EvalResult>('run_eval', { provider, pattern });
      showEval(report);
      evalMessage.textContent = report.model === 'error' ? provider : `${provider} · ${report.model}`;
    } catch (error) {
      evalMessage.textContent = String(error);
    } finally {
      evalRun.disabled = false;
    }
  });

  const mcpRefresh = el<HTMLButtonElement>('mcp-refresh');
  const mcpStatus = el<HTMLButtonElement>('mcp-status');
  const mcpMessage = el('mcp-message');
  const mcpResult = el('mcp-result');
  let hasStatus = false;
  let listed = false;

  async function mcpRequest(action: 'list' | 'status'): Promise<void> {
    if (mcpRefresh.disabled) return;
    mcpRefresh.disabled = true;
    mcpStatus.disabled = true;
    mcpMessage.textContent = action === 'list' ? 'Connecting to the AUM MCP server…' : 'Running aum_status…';
    try {
      if (action === 'list') {
        const { tools } = await invoke<{ tools: McpTool[] }>('mcp_request', { action });
        const rows = tools.map(tool => {
          const row = node('li');
          const name = node('code', tool.name);
          if (tool.name === 'aum_status') row.append(name, node('span', 'Read-only · available'));
          else row.append(name);
          if (tool.description) row.append(node('p', tool.description));
          return row;
        });
        el('mcp-tools').replaceChildren(...rows);
        hasStatus = tools.some(tool => tool.name === 'aum_status');
        listed = true;
        mcpMessage.textContent = `${tools.length} tools · AUM MCP server`;
      } else {
        const result = await invoke<{ isError?: boolean; content: { text?: string }[] }>('mcp_request', { action });
        mcpResult.textContent = result.content.map(({ text }) => {
          if (!text) return '';
          try {
            const response = JSON.parse(text);
            return typeof response?.text === 'string' ? response.text : text;
          } catch {
            return text;
          }
        }).join('\n');
        mcpResult.hidden = false;
        mcpMessage.textContent = result.isError ? 'aum_status returned an error' : 'aum_status result';
      }
    } catch (error) {
      mcpMessage.textContent = String(error);
    } finally {
      mcpRefresh.disabled = false;
      mcpStatus.disabled = !hasStatus;
    }
  }

  mcpRefresh.addEventListener('click', () => void mcpRequest('list'));
  mcpStatus.addEventListener('click', () => void mcpRequest('status'));
  for (const button of buttons) {
    button.addEventListener('click', () => {
      activePane = button.getAttribute('aria-controls')!;
      for (const tab of buttons) {
        const pane = tab.getAttribute('aria-controls')!;
        tab.setAttribute('aria-pressed', String(pane === activePane));
        el(pane).hidden = pane !== activePane;
      }
      if (activePane === 'trace-pane') void refreshTrace();
      if (activePane === 'mcp-pane' && !listed) void mcpRequest('list');
    });
  }

  return () => {
    if (!toolsPane.hidden && activePane === 'trace-pane') void refreshTrace();
  };
}
