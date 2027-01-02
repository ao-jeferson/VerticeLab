// Seções de Configurações, por intenção: um assunto, um lugar.
// A tela e a busca (Ctrl+K) leem esta lista.
import { ArrowUpCircle, Bell, TriangleAlert, Container, DatabaseBackup, HardDrive, KeyRound, LayoutGrid, Network, Palette, Server, SlidersHorizontal, Sparkles, Users, ArrowDownToLine, Smartphone, Wrench } from 'lucide-svelte';

// IDs antigos continuam valendo como atalho para a casa nova do assunto.
export const SETTINGS_ALIASES = {
  variaveis: 'chaves',
  administracao: 'servidor',
  avancadas: 'importar',
};

// Título do grupo é chave de tradução: nada de rótulo fixo em português no menu.
export const SETTINGS_GROUPS = [
  { id: 'conta', titleKey: 'settings.group.conta', ids: ['geral', 'pwa'] },
  { id: 'aparencia', titleKey: 'settings.group.aparencia', ids: ['aparencia', 'widgets'] },
  { id: 'apps', titleKey: 'settings.group.apps', ids: ['servicos', 'atualizar-apps', 'ferramentas', 'backup'] },
  { id: 'ia', titleKey: 'settings.group.ia', ids: ['ia'] },
  { id: 'hosts-rede', titleKey: 'settings.group.hosts-rede', ids: ['hosts', 'rede'] },
  { id: 'seguranca', titleKey: 'settings.group.seguranca', ids: ['usuarios', 'sso', 'chaves'] },
  { id: 'notificacoes', titleKey: 'settings.group.notificacoes', ids: ['notificacoes'] },
  { id: 'sistema', titleKey: 'settings.group.sistema', ids: ['servidor', 'armazenamento', 'importar'] },
  { id: 'perigo', titleKey: 'settings.group.perigo', ids: ['perigo'] },
];

export const SETTINGS_SECTIONS = [
  { id: 'geral', icon: SlidersHorizontal, items: [
    { title: 'Idioma', words: 'língua language inglês português conta sessão sair senha' },
    { title: 'Sessão', words: 'sair logout trocar senha conta segundo fator' },
  ] },
  { id: 'pwa', icon: Smartphone, items: [
    { title: 'App instalado (PWA)', words: 'pwa instalar app instalado standalone cache offline atualizar app' },
    { title: 'Ao abrir um container ou app', words: 'abrir app container nova aba navegador sistema painel perguntar comportamento' },
  ] },
  { id: 'aparencia', icon: Palette, items: [
    { title: 'Tema e cores', words: 'tema escuro claro cor destaque densidade papel de parede fundo' },
  ] },
  { id: 'widgets', icon: LayoutGrid, items: [{ title: 'Widgets do Início', words: 'tempo previsão notas bloco tarefas adicionar remover ordem' }] },
  { id: 'servicos', icon: Container, items: [{ title: 'Apps e serviços', words: 'ocultar esconder grupo container serviço mostrar' }] },
  { id: 'atualizar-apps', icon: ArrowUpCircle, admin: true, items: [
    { title: 'Atualizar apps', words: 'versão nova atualizar todos containers lote prévia confirmar backup' },
  ] },
  { id: 'ferramentas', icon: Wrench, admin: true, items: [{ title: 'Mostrar no painel', words: 'vikunja opentodo tarefas notas mostrar ocultar ferramentas opcionais ia' }] },
  { id: 'ia', icon: Sparkles, admin: true, items: [
    { title: 'Modelos e gateway', words: 'ia ai modelo gateway hades rapido geral codigo chave provedor openai' },
  ] },
  { id: 'backup', icon: DatabaseBackup, admin: true, items: [
    { title: 'Cópia dos apps', words: 'backup kopia cópia restaurar agenda destino chave recuperação' },
  ] },
  { id: 'hosts', icon: Server, admin: true, items: [
    { title: 'Hosts ligados', words: 'komodo hosts servidor remoto orfeu agente periphery licença limite plano tailnet' },
    { title: 'Terminal dos hosts da tailnet', words: 'tailscale tailnet terminal ssh host chave sessão' },
  ] },
  { id: 'rede', icon: Network, admin: true, items: [
    { title: 'Domínio e Cloudflare', words: 'domínio token cloudflare túnel dns endereço certificado' },
    { title: 'Mapa da rede local', words: 'dispositivos aparelhos roteador switch computador ip topologia diagrama' },
  ] },
  { id: 'usuarios', icon: Users, admin: true, items: [{ title: 'Usuários', words: 'conta papel administrador criar usuário' }] },
  { id: 'sso', icon: KeyRound, admin: true, items: [
    { title: 'Login único (SSO)', words: 'sso authelia login único sessão proteger apps domínio auth middleware' },
  ] },
  { id: 'chaves', icon: KeyRound, admin: true, items: [
    { title: 'Chaves e credenciais', words: 'chave credencial token senha api segredo github ia' },
    { title: 'Variáveis avançadas', words: 'env variáveis segredo domínio fuso histórico' },
  ] },
  { id: 'notificacoes', icon: Bell, items: [
    { title: 'Canais de aviso', words: 'ntfy telegram mqtt push alerta aviso' },
    { title: 'Quando avisar', words: 'limite disco temperatura silêncio silenciar alerta' },
  ] },
  { id: 'servidor', icon: Server, admin: true, items: [
    { title: 'Servidor', words: 'nome hostname fuso horário pacotes sistema atualizar host' },
    { title: 'Atualizar o VerticeLab', words: 'versão release atualizar painel notas versão changelog' },
    { title: 'Registro de ações', words: 'auditoria histórico ações' },
  ] },
  { id: 'armazenamento', icon: HardDrive, admin: true, items: [
    { title: 'Disco e limpeza', words: 'espaço disco limpar limpeza docker logs órfãos restos' },
    { title: 'Discos e pastas', words: 'unir discos mover pastas dados armazenamento' },
    { title: 'Serviços do sistema', words: 'systemd journal logs sistema' },
  ] },
  { id: 'importar', icon: ArrowDownToLine, admin: true, items: [
    { title: 'Importar de outro servidor', words: 'ssh importar migrar containers chave' },
  ] },
  { id: 'perigo', icon: TriangleAlert, admin: true, items: [
    { title: 'Zona de perigo', words: 'reiniciar desligar servidor reset resetar estado inicial apagar' },
  ] },
];
