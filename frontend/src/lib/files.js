// Caminhos e texto do gerenciador de arquivos. As regras de acesso ficam no servidor (app/host_files.py).
import { tr, currentLocale } from './i18n.js';

export const joinPath = (dir, name) => `${dir}/${name}`;
export const parentPath = (path) => path.slice(0, path.lastIndexOf('/'));
export const baseName = (path) => path.slice(path.lastIndexOf('/') + 1);

// A pasta liberada que contém o caminho. Com uma dentro da outra, vale a mais específica.
export function rootOf(path, roots) {
  return roots.filter((r) => path === r || path.startsWith(`${r}/`)).sort((a, b) => b.length - a.length)[0] ?? null;
}

// Trilha a partir da pasta liberada: ela inteira primeiro, depois uma parte por pasta.
export function breadcrumbs(path, root) {
  const crumbs = [{ label: root, path: root }];
  let current = root;
  for (const part of path.slice(root.length).split('/').filter(Boolean)) {
    current = joinPath(current, part);
    crumbs.push({ label: part, path: current });
  }
  return crumbs;
}

export function nameError(name) {
  if (!name.trim()) return tr('fl.nameEmpty');
  if (name.includes('/')) return tr('fl.nameSlash');
  if (name === '.' || name === '..') return tr('fl.nameOther');
  return '';
}

// O campo de texto do navegador troca CRLF por LF. Sem isto, salvar mudaria todas as linhas de um arquivo do Windows.
export const usesCrlf = (text) => (text.match(/\r\n/g)?.length ?? 0) > (text.match(/(?<!\r)\n/g)?.length ?? 0);
export const toEditor = (text) => text.replace(/\r\n?/g, '\n');
export const fromEditor = (text, crlf) => (crlf ? text.replace(/\n/g, '\r\n') : text);

export const isImage = (name) => /\.(jpe?g|png|gif|webp)$/i.test(name);
export const downloadUrl = (path) => `/api/files/download?path=${encodeURIComponent(path)}`;
export const imageUrl = (path) => `/api/files/image?path=${encodeURIComponent(path)}`;

// XMLHttpRequest porque o fetch não informa o progresso do envio. Devolve a promessa e como cancelar.
export function sendFile(path, file, overwrite, onProgress) {
  const xhr = new XMLHttpRequest();
  const done = new Promise((resolve, reject) => {
    const fail = (message, code) => reject(Object.assign(new Error(message), { code }));
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((100 * e.loaded) / e.total));
    xhr.onerror = () => fail(tr('fl.uploadDropped'));
    xhr.onabort = () => fail(tr('fl.uploadCanceled'), 'canceled');
    xhr.onload = () => {
      if (xhr.status < 300) return resolve();
      let body = null;
      try { body = JSON.parse(xhr.responseText); } catch {}
      // Sem explicação do painel, a recusa vem do que está na frente dele, como o Cloudflare.
      const refused = xhr.status === 413 ? tr('fl.uploadTooBig') : tr('fl.uploadFailed', { status: xhr.status });
      fail(typeof body?.detail === 'string' ? body.detail : refused, body?.code);
    };
    xhr.open('PUT', `/api/files/upload?path=${encodeURIComponent(path)}&overwrite=${overwrite}`);
    xhr.setRequestHeader('Content-Type', 'application/octet-stream');
    xhr.send(file);
  });
  return { done, cancel: () => xhr.abort() };
}

// Busca na pasta aberta: nome sem diferença de maiúsculas nem de acentos.
const plain = (text) => text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();
export function filterEntries(entries, query) {
  const term = plain(query.trim());
  return term ? entries.filter((e) => plain(e.name).includes(term)) : entries;
}

// Pastas sempre primeiro. Depois, pelo critério escolhido: nome (A a Z), tamanho (maior primeiro) ou data (mais recente primeiro).
export const SORTS = [
  { key: 'name', labelKey: 'fl.sortName' },
  { key: 'size', labelKey: 'fl.sortSize' },
  { key: 'date', labelKey: 'fl.sortDate' },
];
export function sortEntries(entries, key) {
  const byName = (a, b) => a.name.localeCompare(b.name, currentLocale(), { sensitivity: 'base', numeric: true });
  const by = {
    name: byName,
    size: (a, b) => (b.size ?? 0) - (a.size ?? 0) || byName(a, b),
    date: (a, b) => (b.mtime ?? 0) - (a.mtime ?? 0) || byName(a, b),
  }[key] ?? byName;
  const folderFirst = (a, b) => (a.kind === 'dir' ? 0 : 1) - (b.kind === 'dir' ? 0 : 1);
  return [...entries].sort((a, b) => folderFirst(a, b) || by(a, b));
}
