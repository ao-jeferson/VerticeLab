// Caminhos e texto do gerenciador de arquivos. As regras de acesso ficam no servidor (app/host_files.py).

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
  if (!name.trim()) return 'Digite um nome.';
  if (name.includes('/')) return 'O nome não pode ter barra.';
  if (name === '.' || name === '..') return 'Escolha outro nome.';
  return '';
}

// O campo de texto do navegador troca CRLF por LF. Sem isto, salvar mudaria todas as linhas de um arquivo do Windows.
export const usesCrlf = (text) => (text.match(/\r\n/g)?.length ?? 0) > (text.match(/(?<!\r)\n/g)?.length ?? 0);
export const toEditor = (text) => text.replace(/\r\n?/g, '\n');
export const fromEditor = (text, crlf) => (crlf ? text.replace(/\n/g, '\r\n') : text);
