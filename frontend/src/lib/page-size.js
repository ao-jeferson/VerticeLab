// Quantos itens cada lista mostra por vez. A escolha fica neste navegador, uma para cada lista.
export const PAGE_SIZES = [10, 20, 50, 100, 0]; // 0: todos, também na API
const KEY = 'vl-page-size';

function read() {
  try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; }
}

export function pageSize(list, fallback) {
  const saved = read()[list];
  return PAGE_SIZES.includes(saved) ? saved : fallback;
}

export function savePageSize(list, size) {
  try { localStorage.setItem(KEY, JSON.stringify({ ...read(), [list]: size })); } catch { /* vale só até recarregar */ }
}
