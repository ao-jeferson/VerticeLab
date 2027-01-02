// "O que há de novo nesta versão": destaques por versão, nos três idiomas, e a regra de quando mostrar.
// A última versão vista fica só neste navegador (localStorage). Nada disso vai ao servidor.

export const KEY = 'vl-novidades-vista';

// route e section apontam para a tela certa (ver template/store.js e nav.js). Sem route, o item só cita o caminho.
export const HIGHLIGHTS = {
  '4.23.0': [
    { text: { 'pt-BR': 'Painel traduzido por dentro em português, inglês e espanhol: navegação, busca, notificações, Visão Geral, Operação, detalhe do app, Configurações, Apps, Loja, Início, Arquivos e backup. Textos crus vindos da API, do backend ou do catálogo continuam como vêm.', en: 'Panel translated inside in Portuguese, English and Spanish: navigation, search, notifications, Overview, Operation, app details, Settings, Apps, Store, Home, Files and backup. Raw texts from the API, backend or catalog stay as they come.', es: 'Panel traducido por dentro en portugués, inglés y español: navegación, búsqueda, notificaciones, Vista general, Operación, detalle de la app, Configuración, Apps, Tienda, Inicio, Archivos y copia de seguridad. Los textos crudos de la API, el backend o el catálogo siguen como vienen.' }, place: { 'pt-BR': 'Todo o painel', en: 'Whole panel', es: 'Todo el panel' } },
    { text: { 'pt-BR': 'Segundo fator com QR code gerado no próprio navegador; chave manual e link de configuração ficam recolhidos.', en: 'Two-factor with a QR code generated in your own browser; the manual key and setup link stay collapsed.', es: 'Segundo factor con código QR generado en tu propio navegador; la clave manual y el enlace de configuración quedan recogidos.' }, place: { 'pt-BR': 'Configurações > Segurança', en: 'Settings > Security', es: 'Configuración > Seguridad' } },
    { text: { 'pt-BR': 'Telegram com tópico e envio silencioso, ntfy com prioridade e link, erros legíveis nos dois, e as conexões de IA listadas no menu IA.', en: 'Telegram with topic and silent sending, ntfy with priority and link, readable errors in both, and AI connections listed in the AI menu.', es: 'Telegram con tema y envío silencioso, ntfy con prioridad y enlace, errores legibles en ambos, y las conexiones de IA listadas en el menú IA.' }, place: { 'pt-BR': 'Configurações > Notificações e menu IA', en: 'Settings > Notifications and AI menu', es: 'Configuración > Notificaciones y menú IA' } },
  ],
  '4.22.0': [
    { text: { 'pt-BR': 'Layout opcional Módulos: opções principais no topo e lateral do módulo aberto. O atual continua o padrão.', en: 'Optional Modules layout: main options on top and a sidebar for the open module. The current layout stays the default.', es: 'Diseño opcional Módulos: opciones principales arriba y lateral del módulo abierto. El actual sigue siendo el predeterminado.' }, place: { 'pt-BR': 'Aparência > Layout do painel', en: 'Appearance > Panel layout', es: 'Apariencia > Diseño del panel' }, route: 'configuracoes', section: 'aparencia' },
    { text: { 'pt-BR': 'Tema claro de primeira classe, menu IA próprio, pin e grupos de apps e a logo nova do VerticeLab.', en: 'First-class light theme, own AI menu, pin and app groups and the new VerticeLab logo.', es: 'Tema claro de primera clase, menú IA propio, pin y grupos de apps y el nuevo logo de VerticeLab.' }, place: { 'pt-BR': 'Painel', en: 'Panel', es: 'Panel' } },
  ],
  '4.21.0': [
    { text: { 'pt-BR': 'Login único (SSO) com Authelia: estado, plano com diff mascarado e próximo passo em Configurações > Segurança.', en: 'Single sign-on (SSO) with Authelia: state, masked-diff plan and next step in Settings > Security.', es: 'Inicio de sesión único (SSO) con Authelia: estado, plan con diff enmascarado y siguiente paso en Configuración > Seguridad.' }, place: { 'pt-BR': 'Configurações > Login único (SSO)', en: 'Settings > Single sign-on (SSO)', es: 'Configuración > Inicio de sesión único (SSO)' }, route: 'configuracoes', section: 'sso' },
  ],
  '4.20.0': [
    { text: { 'pt-BR': 'Apps homologados ganham Integração com IA na instalação e no detalhe; Nextcloud e Paperless sobem com o banco obrigatório.', en: 'Approved apps get AI integration on install and in details; Nextcloud and Paperless start with their required database.', es: 'Las apps homologadas ganan Integración con IA al instalar y en el detalle; Nextcloud y Paperless arrancan con su base obligatoria.' }, place: { 'pt-BR': 'Loja e Apps', en: 'Store and Apps', es: 'Tienda y Apps' } },
  ],
  '4.19.0': [
    { text: { 'pt-BR': 'Botão direito agora abre o menu do VerticeLab, com opções do contexto: campo, link, imagem, seleção, terminal ou página.', en: 'Right-click now opens the VerticeLab menu, with options for the context: field, link, image, selection, terminal or page.', es: 'El clic derecho ahora abre el menú de VerticeLab, con opciones del contexto: campo, enlace, imagen, selección, terminal o página.' }, place: { 'pt-BR': 'Todo o painel', en: 'Whole panel', es: 'Todo el panel' } },
  ],
  '4.18.0': [
    { text: { 'pt-BR': 'Home v4 com quadros Casa, Mídia, Monitoramento e Jogos, separada da Visão Geral.', en: 'Home v4 with Casa, Media, Monitoring and Games boards, separate from Overview.', es: 'Home v4 con tableros Casa, Media, Monitoreo y Juegos, separada de la Vista general.' }, place: { 'pt-BR': 'Home', en: 'Home', es: 'Home' }, route: 'inicio-apps' },
    { text: { 'pt-BR': 'Integrações: login uma vez para muitos widgets, segredo só no servidor, teste antes de salvar.', en: 'Integrations: sign in once for many widgets, secret only on the server, test before saving.', es: 'Integraciones: inicia sesión una vez para muchos widgets, secreto solo en el servidor, prueba antes de guardar.' }, place: { 'pt-BR': 'Home > Integrações', en: 'Home > Integrations', es: 'Home > Integraciones' }, route: 'inicio-apps' },
  ],
  '4.7.0': [
    {
      text: {
        'pt-BR': 'Arraste os widgets para trocar a ordem. A ordem fica salva na sua conta e vale em todos os aparelhos.',
        en: 'Drag widgets to change their order. The order is saved to your account and applies on every device.',
        es: 'Arrastre los widgets para cambiar su orden. El orden se guarda en su cuenta y vale en todos los dispositivos.',
      },
      place: { 'pt-BR': 'Início > Organizar', en: 'Home > Organize', es: 'Inicio > Organizar' },
      route: 'inicio',
    },
    {
      text: {
        'pt-BR': 'Widgets novos: relógio, contagem regressiva, feed RSS, Trello, Uptime Kuma, servidor Minecraft e calendário .ics.',
        en: 'New widgets: clock, countdown, RSS feed, Trello, Uptime Kuma, Minecraft server and .ics calendar.',
        es: 'Widgets nuevos: reloj, cuenta regresiva, feed RSS, Trello, Uptime Kuma, servidor Minecraft y calendario .ics.',
      },
      place: { 'pt-BR': 'Início > Organizar', en: 'Home > Organize', es: 'Inicio > Organizar' },
      route: 'inicio',
    },
    {
      text: {
        'pt-BR': 'Loja mais completa: escolha onde instalar e onde ficam os dados, fixe favoritos e instale stacks inteiras de uma vez.',
        en: 'A richer Store: choose where an app installs and where its data lives, pin favorites and install whole stacks at once.',
        es: 'Tienda más completa: elija dónde instalar y dónde quedan los datos, fije favoritos e instale stacks enteras de una vez.',
      },
      place: { 'pt-BR': 'Loja', en: 'Store', es: 'Tienda' },
      route: 'loja',
    },
    {
      text: {
        'pt-BR': 'Atualize todos os apps de uma vez, com prévia e confirmação antes de mexer em qualquer um.',
        en: 'Update all apps at once, with a preview and a confirmation before anything changes.',
        es: 'Actualice todos los apps de una vez, con vista previa y confirmación antes de cambiar cualquiera.',
      },
      place: { 'pt-BR': 'Apps', en: 'Apps', es: 'Apps' },
      route: 'gitops',
    },
    {
      text: {
        'pt-BR': 'Diagrama de rede e de dispositivos, para ver como tudo está conectado.',
        en: 'Network and device diagram, to see how everything is connected.',
        es: 'Diagrama de red y de dispositivos, para ver cómo está conectado todo.',
      },
      place: { 'pt-BR': 'Configurações > Rede', en: 'Settings > Network', es: 'Configuración > Red' },
      route: 'configuracoes',
      section: 'rede',
    },
    {
      text: {
        'pt-BR': 'Português (Brasil), inglês e espanhol. Escolha o idioma na sua conta.',
        en: 'Português (Brasil), English and Español. Pick your language in your account.',
        es: 'Português (Brasil), inglés y español. Elija el idioma en su cuenta.',
      },
      place: { 'pt-BR': 'Configurações > Conta e idioma', en: 'Settings > Account and language', es: 'Configuración > Cuenta e idioma' },
      route: 'configuracoes',
      section: 'geral',
    },
  ],
};

// Textos fixos da janela. Chave nova entra nos três idiomas; sem tradução, cai no inglês.
export const UI = {
  'pt-BR': {
    title: 'O que há de novo nesta versão',
    version: 'Versão',
    go: 'Abrir',
    notes: 'Notas completas da versão',
    close: 'Fechar',
    empty: 'Veja as notas completas abaixo.',
  },
  en: {
    title: "What's new in this version",
    version: 'Version',
    go: 'Open',
    notes: 'Full release notes',
    close: 'Close',
    empty: 'See the full release notes below.',
  },
  es: {
    title: 'Novedades de esta versión',
    version: 'Versión',
    go: 'Abrir',
    notes: 'Notas completas de la versión',
    close: 'Cerrar',
    empty: 'Vea las notas completas abajo.',
  },
};

export const pick = (byLocale, loc) => byLocale?.[loc] || byLocale?.en || '';

export const highlightsFor = (version) => HIGHLIGHTS[version] || [];

// Mostra uma vez por versão: só quando a versão instalada é diferente da última vista neste navegador.
export function shouldShow(version, seen) {
  return Boolean(version) && seen !== version;
}

export function lastSeen(storage = globalThis.localStorage) {
  try { return storage.getItem(KEY); } catch { return null; }
}

export function markSeen(version, storage = globalThis.localStorage) {
  try { storage.setItem(KEY, version); } catch { /* sem armazenamento, a janela volta na próxima carga */ }
}
