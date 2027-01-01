// Regras puras de navegação ([C13]), sem ícones, para poder testar no Node.
// A lista com ícones mora em template/nav.js.

// Qual item acende para a rota atual. Configurações acende pela seção aberta.
export function activeNavId(route, section = '') {
  if (route === 'inicio') return 'visao-geral';
  if (route === 'inicio-apps') return 'home';
  if (route === 'apps') return 'apps';
  if (route === 'loja') return 'loja';
  if (route === 'arquivos') return 'arquivos';
  if (route === 'gitops') return 'conteineres';
  if (route === 'historico') return 'logs';
  if (route === 'configuracoes') {
    if (section === 'backup') return 'backups';
    if (section === 'ia') return 'ia';
    if (section === 'rede') return 'rede';
    if (section === 'hosts') return 'hosts-ligados';
    if (section === 'servidor' || section === 'administracao') return 'sistema';
    return 'configuracoes';
  }
  if (route === 'operacao') return 'operacao';
  if (route === 'mais') return 'ajuda';
  return '';
}

// Item só de admin sem tela alternativa não aparece para usuário comum;
// com fallback, continua visível e o clique leva à alternativa.
export const navVisible = (item, role) => !item.admin || role === 'admin' || !!item.fallback;
export const visibleItems = (items, role) => items.filter((i) => navVisible(i, role));
export const visibleGroups = (groups, role) => groups
  .map((g) => ({ ...g, items: visibleItems(g.items, role) }))
  .filter((g) => g.items.length);
