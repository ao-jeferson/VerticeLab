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
    { titleKey: 'settings.item.language', words: 'língua language inglês português conta sessão sair senha' },
    { titleKey: 'settings.item.session', words: 'sair logout trocar senha conta segundo fator' },
  ] },
  { id: 'pwa', icon: Smartphone, items: [
    { titleKey: 'settings.item.pwaInstalled', words: 'pwa instalar app instalado standalone cache offline atualizar app' },
    { titleKey: 'settings.item.openContainerApp', words: 'abrir app container nova aba navegador sistema painel perguntar comportamento' },
  ] },
  { id: 'aparencia', icon: Palette, items: [
    { titleKey: 'settings.item.themeColors', words: 'tema escuro claro cor destaque densidade papel de parede fundo' },
  ] },
  { id: 'widgets', icon: LayoutGrid, items: [{ titleKey: 'settings.item.homeWidgets', words: 'tempo previsão notas bloco tarefas adicionar remover ordem' }] },
  { id: 'servicos', icon: Container, items: [{ titleKey: 'settings.item.appsServices', words: 'ocultar esconder grupo container serviço mostrar' }] },
  { id: 'atualizar-apps', icon: ArrowUpCircle, admin: true, items: [
    { titleKey: 'settings.item.updateApps', words: 'versão nova atualizar todos containers lote prévia confirmar backup' },
  ] },
  { id: 'ferramentas', icon: Wrench, admin: true, items: [{ titleKey: 'settings.item.showPanel', words: 'vikunja opentodo tarefas notas mostrar ocultar ferramentas opcionais ia' }] },
  { id: 'ia', icon: Sparkles, admin: true, items: [
    { titleKey: 'settings.item.modelsGateway', words: 'ia ai modelo gateway hades rapido geral codigo chave provedor openai' },
  ] },
  { id: 'backup', icon: DatabaseBackup, admin: true, items: [
    { titleKey: 'settings.item.appsCopy', words: 'backup kopia cópia restaurar agenda destino chave recuperação' },
  ] },
  { id: 'hosts', icon: Server, admin: true, items: [
    { titleKey: 'settings.item.hostsLinked', words: 'komodo hosts servidor remoto orfeu agente periphery licença limite plano tailnet' },
    { titleKey: 'settings.item.tailscaleTerminal', words: 'tailscale tailnet terminal ssh host chave sessão' },
  ] },
  { id: 'rede', icon: Network, admin: true, items: [
    { titleKey: 'settings.item.domainCloudflare', words: 'domínio token cloudflare túnel dns endereço certificado' },
    { titleKey: 'settings.item.localNetworkMap', words: 'dispositivos aparelhos roteador switch computador ip topologia diagrama' },
  ] },
  { id: 'usuarios', icon: Users, admin: true, items: [{ titleKey: 'settings.item.users', words: 'conta papel administrador criar usuário' }] },
  { id: 'sso', icon: KeyRound, admin: true, items: [
    { titleKey: 'settings.item.sso', words: 'sso authelia login único sessão proteger apps domínio auth middleware' },
  ] },
  { id: 'chaves', icon: KeyRound, admin: true, items: [
    { titleKey: 'settings.item.keysCredentials', words: 'chave credencial token senha api segredo github ia' },
    { titleKey: 'settings.item.advancedVars', words: 'env variáveis segredo domínio fuso histórico' },
  ] },
  { id: 'notificacoes', icon: Bell, items: [
    { titleKey: 'settings.item.warningChannels', words: 'ntfy telegram mqtt push alerta aviso' },
    { titleKey: 'settings.item.whenWarn', words: 'limite disco temperatura silêncio silenciar alerta' },
  ] },
  { id: 'servidor', icon: Server, admin: true, items: [
    { titleKey: 'settings.item.server', words: 'nome hostname fuso horário pacotes sistema atualizar host' },
    { titleKey: 'settings.item.updateVertice', words: 'versão release atualizar painel notas versão changelog' },
    { titleKey: 'settings.item.actionLog', words: 'auditoria histórico ações' },
  ] },
  { id: 'armazenamento', icon: HardDrive, admin: true, items: [
    { titleKey: 'settings.item.diskCleanup', words: 'espaço disco limpar limpeza docker logs órfãos restos' },
    { titleKey: 'settings.item.disksFolders', words: 'unir discos mover pastas dados armazenamento' },
    { titleKey: 'settings.item.systemServices', words: 'systemd journal logs sistema' },
  ] },
  { id: 'importar', icon: ArrowDownToLine, admin: true, items: [
    { titleKey: 'settings.item.importServer', words: 'ssh importar migrar containers chave' },
  ] },
  { id: 'perigo', icon: TriangleAlert, admin: true, items: [
    { titleKey: 'settings.item.dangerZone', words: 'reiniciar desligar servidor reset resetar estado inicial apagar' },
  ] },
];
