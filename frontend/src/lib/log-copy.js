// Monta o texto do log para copiar: busca as últimas N linhas (ou o log inteiro) e aplica o filtro, se houver.
import { api } from './api.js';
import { stripAnsi } from './format.js';

export const COPY_SIZES = [
  { id: 'full', label: 'Completo' },
  { id: 100, label: 'Últimas 100' },
  { id: 500, label: 'Últimas 500' },
  { id: 1000, label: 'Últimas 1000' },
];

export async function logTextFor(name, size, query = '') {
  const url = size === 'full'
    ? `/api/containers/${encodeURIComponent(name)}/logs?full=1`
    : `/api/containers/${encodeURIComponent(name)}/logs?tail=${size}`;
  const r = await api(url);
  let lines = stripAnsi(r.logs).split('\n').filter(Boolean);
  const q = query.trim().toLowerCase();
  if (q) lines = lines.filter((l) => l.toLowerCase().includes(q));
  return lines.join('\n');
}
