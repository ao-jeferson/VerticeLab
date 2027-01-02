// Modos de shell do painel. O padrão é o redesenho aprovado em 02/01/2027:
// navegação única com 5 lugares (Início, Apps, Loja, Arquivos, Sistema),
// sem menu no topo duplicando a lateral. Os modos antigos ficam acessíveis
// em Aparência como reserva: 'atual' (topo + lateral completa) e 'modulos'
// (pedido de 2027-01-01: topo principal + lateral do módulo aberto).
// Aqui só a regra pura, sem ícones, para testar no Node; os itens com ícone
// moram em template/nav.js e o mapa de lugares/hash em lib/redesenho-nav.js.

export const SHELL_MODES = ['redesenho', 'atual', 'modulos'];
export const SHELL_DEFAULT = 'redesenho';

export const sanitizeShell = (v) => (SHELL_MODES.includes(v) ? v : SHELL_DEFAULT);

// Módulos do topo no modo opcional, na ordem da barra.
export const MODULE_IDS = ['home', 'visao-geral', 'hosts', 'apps', 'loja', 'arquivos', 'sistema'];

// Qual módulo do topo acende para a rota atual. Configurações se divide:
// hosts/rede pertencem ao módulo Hosts; o resto, ao Sistema.
export function moduleForRoute(route, section = '') {
  if (route === 'inicio-apps') return 'home';
  if (route === 'inicio') return 'visao-geral';
  if (route === 'operacao' || route === 'historico' || route === 'gitops') return 'hosts';
  if (route === 'apps') return 'apps';
  if (route === 'loja') return 'loja';
  if (route === 'arquivos') return 'arquivos';
  if (route === 'configuracoes' && (section === 'hosts' || section === 'rede')) return 'hosts';
  return 'sistema';
}
