export type Mark = '.' | ';' | '?' | '!' | ':';

type Input =
  | { kind: 'empty' }
  | { kind: 'approval' }
  | { kind: 'local'; text: string }
  | { kind: 'preview'; text: string; output: string }
  | { kind: 'prompt'; text: string; display?: string };

export function parseInput(value: string, awaitingApproval: boolean): Input {
  const text = value.trim();
  if (!text) return { kind: 'empty' };
  if (awaitingApproval) return text === '.' ? { kind: 'approval' } : { kind: 'empty' };

  if (/^;\s*:+$/.test(text)) {
    return { kind: 'preview', text, output: 'Colon approval marks are undefined in local AUM mode.' };
  }
  if (text.startsWith(';')) return { kind: 'local', text };

  const shell = text.startsWith('!');
  if (text.endsWith('?')) {
    const target = text.slice(shell ? 1 : 0, -1).trim();
    const output = target
      ? `Dry run · would ${shell ? 'ask the agent to run in its shell' : 'send to the agent'}:\n${target}`
      : 'Add a command or message before the dry-run mark.';
    return { kind: 'preview', text, output };
  }
  if (shell) {
    const command = text.slice(1).trim();
    if (!command) return { kind: 'preview', text, output: 'Add a shell command after !.' };
    return {
      kind: 'prompt',
      display: text,
      text: `Run this command using your shell tool and its normal approval policy:\n${command}`,
    };
  }
  if (text === ':') {
    return { kind: 'prompt', display: text, text: '..' };
  }
  if (text === '::' || text === ':::') {
    return {
      kind: 'prompt',
      display: text,
      text: text === '::'
        ? 'Fourth-level approval (square) for the immediately preceding proposal. Proceed within its approved scope and required permission checks.'
        : 'Final approval and sign-off on the immediately preceding work. Close the topic without taking further action.',
    };
  }
  if (text.endsWith('!')) {
    return {
      kind: 'prompt',
      display: text,
      text: `${text.slice(0, -1).trimEnd()}\n\nProceed with this request, subject to the normal approval policy.`,
    };
  }
  return { kind: 'prompt', text };
}

export function insertMark(value: string, mark: Mark, prefixBang = false): string {
  const text = value.trim();
  if (mark === '.') return '.';
  if (mark === ':') {
    if (!text) return ':';
    return /^:{1,2}$/.test(text) ? text + ':' : text;
  }
  if (mark === ';' || (mark === '!' && (prefixBang || !text))) {
    return text.startsWith(mark) ? text : mark + text;
  }
  return text.endsWith(mark) ? text : text + mark;
}
