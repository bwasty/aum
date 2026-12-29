import { invoke } from '@tauri-apps/api/core';

export interface AumResult {
  code: string;
  text: string;
  suggestion: string | null;
}

export interface HistoryEntry {
  input: string;
  output: AumResult;
}

export async function executeCommand(line: string): Promise<AumResult> {
  return invoke<AumResult>('execute_command', { line });
}

export async function getCompletions(prefix: string): Promise<string[]> {
  return invoke<string[]>('get_completions', { prefix });
}

export async function getHistory(): Promise<HistoryEntry[]> {
  return invoke<HistoryEntry[]>('get_history');
}

export async function clearHistory(): Promise<void> {
  return invoke<void>('clear_history');
}

export async function getTasksPreview(): Promise<string> {
  return invoke<string>('get_tasks_preview');
}

export async function getHud(): Promise<string> {
  return invoke<string>('get_hud');
}

export async function getKnownWords(): Promise<string[]> {
  return invoke<string[]>('get_known_words');
}
