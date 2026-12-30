import './style.css';
import { invoke } from '@tauri-apps/api/core';
import { initHarness } from './harness';
import { initWorkbench } from './workbench';

const board = document.querySelector<HTMLElement>('#board-pane')!;
const boardToggle = document.querySelector<HTMLButtonElement>('#toggle-board')!;
const stage = document.querySelector<HTMLElement>('#stage-content')!;

async function refreshBoard(): Promise<void> {
  if (board.hidden) return;
  try {
    stage.textContent = await invoke<string>('get_tasks_preview');
  } catch (error) {
    stage.textContent = String(error);
  }
}

boardToggle.addEventListener('click', () => {
  board.hidden = !board.hidden;
  boardToggle.setAttribute('aria-expanded', String(!board.hidden));
  void refreshBoard();
});

const refreshTools = initWorkbench();
initHarness(() => {
  refreshTools();
  void refreshBoard();
});
