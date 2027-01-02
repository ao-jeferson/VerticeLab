// Layout opcional do painel (pedido do dono em 2027-01-01): o atual continua
// sendo o padrão; quem quiser liga o modo "módulos" em Aparência. Nesse modo o
// menu principal fica no topo e a barra lateral mostra as opções do módulo
// aberto (clicou Hosts no topo, a lateral vira as opções do host). Aqui só a
// regra pura, sem ícones, para testar no Node; os itens com ícone moram em
// template/nav.js.

export const SHELL_MODES = ['atual', 'modulos'];
export const SHELL_DEFAULT = 'atual';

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
