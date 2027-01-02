// Pede uma ação ao painel e atualiza as listas que dependem dela, também quando a ação falha no meio.
import { apiPost } from './api.js';
import { containers, routes } from './live.js';

async function send(path) {
  try {
    return await apiPost(path, {});
  } finally {
    await Promise.all([containers.refresh(), routes.refresh()]);
  }
}

export const appAction = (id, action) => send(`/api/apps/${encodeURIComponent(id)}/action?action=${action}`);
export const containerAction = (name, action) => send(`/api/containers/${encodeURIComponent(name)}/action?action=${action}`);

export const ACTION_LABELS = {
  start: ['action.start', 'action.starting'],
  stop: ['action.stop', 'action.stopping'],
  restart: ['action.restart', 'action.restarting'],
  pause: ['action.pause', 'action.pausing'],
  unpause: ['action.unpause', 'action.unpausing'],
};
