// Toasts do painel: feedback curto e visível (ex.: link copiado). Um só lugar,
// para copiar nunca ser silencioso. A fila é pura e testada em toast.test.js.
import { writable } from 'svelte/store';

export const TOAST_MS = 3200;
let nextId = 1;
export const toasts = writable([]);

export function showToast(text, tone = 'ok', ms = TOAST_MS) {
  if (!text) return null;
  const id = nextId++;
  toasts.update((list) => [...list.slice(-2), { id, text, tone }]);
  if (ms > 0 && typeof setTimeout === 'function') {
    setTimeout(() => dismissToast(id), ms);
  }
  return id;
}

export function dismissToast(id) {
  toasts.update((list) => list.filter((toast) => toast.id !== id));
}
