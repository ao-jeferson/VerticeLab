// Bloco de notas do Início: salva sozinho depois de uma pausa na digitação.
// O rascunho vive aqui, e não no componente, para não se perder ao trocar de tela.
import { writable, get } from 'svelte/store';
import { api, apiPost } from './api.js';

const WAIT = 800;
const drafts = new Map();

const server = {
  // keepalive termina a gravação mesmo com a aba fechando; o navegador só aceita até 64 KB.
  save: (id, body) => apiPost(`/api/widgets/${id}/note`, body, 'PUT', { keepalive: new Blob([JSON.stringify(body)]).size < 60000 }),
  load: async (id) => (await api('/api/widgets')).widgets.find((w) => w.id === id),
};

// status: saved, dirty (vai salvar), saving, error ou conflict (mudou em outro aparelho; theirs é a versão de lá).
export function createNote(widget, { save, load } = server, wait = WAIT) {
  const { id } = widget;
  let rev = widget.rev;
  let timer;
  const state = writable({ title: widget.title, text: widget.text, status: 'saved', error: '', theirs: null });
  const patch = (p) => state.update((s) => ({ ...s, ...p }));

  async function flush() {
    clearTimeout(timer);
    const { title, text, status } = get(state);
    if (status !== 'dirty' && status !== 'error') return;
    patch({ status: 'saving', error: '' });
    try {
      rev = (await save(id, { rev, title, text })).rev;
      const now = get(state);
      if (now.title === title && now.text === text) return patch({ status: 'saved' });
      patch({ status: 'dirty' }); // continuou digitando durante a gravação
      schedule();
    } catch (e) {
      if (e.code !== 'conflict') return patch({ status: 'error', error: e.message });
      const theirs = await load(id).catch(() => null);
      patch(theirs ? { status: 'conflict', theirs } : { status: 'error', error: e.message });
    }
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(flush, wait);
  }

  function adopt(w) {
    rev = w.rev;
    patch({ title: w.title, text: w.text, status: 'saved', error: '', theirs: null });
  }

  return {
    subscribe: state.subscribe,
    flush,
    edit(change) {
      const { status } = get(state);
      patch(change);
      // Gravando, flush percebe a mudança ao terminar; em conflito, espera a escolha da pessoa.
      if (status === 'saving' || status === 'conflict') return;
      patch({ status: 'dirty' });
      schedule();
    },
    // Leitura nova da API: só entra se aqui não houver nada por salvar.
    sync(w) { if (get(state).status === 'saved' && w.rev > rev) adopt(w); },
    useTheirs() { adopt(get(state).theirs); },
    keepMine() {
      rev = get(state).theirs.rev;
      patch({ status: 'dirty', theirs: null });
      return flush();
    },
  };
}

export function openNote(widget) {
  if (!drafts.has(widget.id)) drafts.set(widget.id, createNote(widget));
  return drafts.get(widget.id);
}

// O texto como está na tela, mesmo que ainda não tenha sido salvo.
export const noteText = (widget) => (drafts.has(widget.id) ? get(drafts.get(widget.id)).text : widget.text);
