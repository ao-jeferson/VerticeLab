// Idiomas da interface. Chaves novas entram nos dois dicionários; sem tradução, cai no pt-BR.
import { writable, derived } from 'svelte/store';

export const LANGUAGES = { 'pt-BR': 'Português (Brasil)', en: 'English' };

const DICT = {
  'pt-BR': {
    'nav.home': 'Início',
    'nav.gitops': 'Apps',
    'nav.store': 'Loja',
    'nav.files': 'Arquivos',
    'nav.ops': 'Operação',
    'nav.history': 'Histórico',
    'nav.appearance': 'Aparência',
    'nav.uikit': 'UI Kit',
    'nav.settings': 'Configurações',
    'settings.title': 'Configurações',
    'settings.subtitle': 'Conta, usuários, serviços e administração.',
    'settings.section.geral': 'Conta e idioma',
    'settings.section.usuarios': 'Usuários',
    'settings.section.servicos': 'Serviços',
    'settings.section.widgets': 'Widgets',
    'settings.section.rede': 'Rede',
    'settings.section.backup': 'Backup',
    'settings.section.notificacoes': 'Notificações',
    'settings.section.variaveis': 'Domínio e chaves',
    'settings.section.administracao': 'Administração',
    'settings.section.avancadas': 'Avançadas',
    'settings.language': 'Idioma',
    'settings.language.help': 'Vale para a sua conta. Cada usuário escolhe o próprio idioma.',
    'settings.users': 'Usuários',
    'settings.users.add': 'Adicionar usuário',
    'settings.users.role': 'Papel',
    'settings.users.remove': 'Remover',
    'settings.reset': 'Voltar ao estado inicial',
    'settings.reset.help': 'Apaga configuração, contas e a data de instalação. O assistente volta a ser a tela inicial.',
    'settings.reset.confirm': 'Digite RESETAR para confirmar',
    'settings.reset.button': 'Voltar ao estado inicial',
    'wizard.restart': 'Recomeçar do zero',
    'wizard.restart.confirm': 'Recomeçar apaga o que foi preenchido até aqui. Continuar?',
    'login.title': 'Entrar',
  },
  en: {
    'nav.home': 'Home',
    'nav.gitops': 'Apps',
    'nav.store': 'Store',
    'nav.files': 'Files',
    'nav.ops': 'Operations',
    'nav.history': 'History',
    'nav.appearance': 'Appearance',
    'nav.uikit': 'UI Kit',
    'nav.settings': 'Settings',
    'settings.title': 'Settings',
    'settings.subtitle': 'Account, users, services and administration.',
    'settings.section.geral': 'Account and language',
    'settings.section.usuarios': 'Users',
    'settings.section.servicos': 'Services',
    'settings.section.widgets': 'Widgets',
    'settings.section.rede': 'Network',
    'settings.section.backup': 'Backup',
    'settings.section.notificacoes': 'Notifications',
    'settings.section.variaveis': 'Domain and keys',
    'settings.section.administracao': 'Administration',
    'settings.section.avancadas': 'Advanced',
    'settings.language': 'Language',
    'settings.language.help': 'Applies to your account. Each user picks their own language.',
    'settings.users': 'Users',
    'settings.users.add': 'Add user',
    'settings.users.role': 'Role',
    'settings.users.remove': 'Remove',
    'settings.reset': 'Back to initial state',
    'settings.reset.help': 'Erases configuration, accounts and the install date. The setup wizard becomes the home screen again.',
    'settings.reset.confirm': 'Type RESETAR to confirm',
    'settings.reset.button': 'Back to initial state',
    'wizard.restart': 'Start over',
    'wizard.restart.confirm': 'Starting over erases what was filled in so far. Continue?',
    'login.title': 'Sign in',
  },
};

const saved = typeof localStorage !== 'undefined' ? localStorage.getItem('vl-locale') : null;
export const locale = writable(saved && DICT[saved] ? saved : 'pt-BR');

export function setLocale(code) {
  if (!DICT[code]) return;
  locale.set(code);
  if (typeof localStorage !== 'undefined') localStorage.setItem('vl-locale', code);
}

export const t = derived(locale, ($l) => (key) => DICT[$l]?.[key] ?? DICT['pt-BR'][key] ?? key);
