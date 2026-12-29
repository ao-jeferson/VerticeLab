// Seções de Configurações. A tela e a busca (Ctrl+K) leem esta lista.
// items: blocos de cada seção que a busca também encontra. title é o título do bloco na tela; words, outras palavras.
import { ArrowUpCircle, Bell, Wrench, Container, DatabaseBackup, KeyRound, LayoutGrid, Network, ShieldCheck, SlidersHorizontal, Users, ArrowDownToLine } from 'lucide-svelte';

// Agrupamento do menu de Configurações. Cada seção aparece em um grupo; grupo sem seção visível some.
// Seção que não estiver em nenhum grupo vai para 'Outros' (a tela não perde nada novo).
export const SETTINGS_GROUPS = [
  { title: 'Conta', ids: ['geral', 'usuarios'] },
  { title: 'Aparência', ids: ['widgets'] },
  { title: 'Apps e Loja', ids: ['servicos', 'atualizar-apps'] },
  { title: 'Armazenamento e backup', ids: ['backup'] },
  { title: 'Rede e domínio', ids: ['rede'] },
  { title: 'Segurança e acesso', ids: ['variaveis'] },
  { title: 'Servidor e atualização', ids: ['administracao', 'avancadas'] },
  { title: 'Sistema e limpeza', ids: ['notificacoes'] },
];

export const SETTINGS_SECTIONS = [
  { id: 'geral', icon: SlidersHorizontal, items: [
    { title: 'Idioma', words: 'língua language inglês português' },
    { title: 'Sessão', words: 'sair logout trocar senha conta' },
  ] },
  { id: 'usuarios', icon: Users, admin: true, items: [] },
  { id: 'servicos', icon: Container, items: [{ title: 'Containers e serviços', words: 'ocultar esconder grupo widget rede' }] },
  { id: 'rede', icon: Network, admin: true, items: [{ title: 'Diagrama de rede', words: 'dispositivos aparelhos modem roteador switch computador placa desenvolvimento ip ligação topologia' }] },
  { id: 'ferramentas', icon: Wrench, admin: true, items: [{ title: 'Ferramentas integradas (opcionais)', words: 'vikunja opentodo tarefas todo lista instalar remover login senha sem integração' }] },
  { id: 'widgets', icon: LayoutGrid, items: [{ title: 'Widgets do Início', words: 'tempo previsão notas bloco status container serviço adicionar remover ordem' }] },
  { id: 'notificacoes', icon: Bell, items: [
    { title: 'Canais de notificação', words: 'ntfy telegram mqtt push alerta aviso' },
    { title: 'Quando avisar', words: 'limite disco memória temperatura silêncio silenciar alerta espera' },
  ] },
  { id: 'backup', icon: DatabaseBackup, admin: true, items: [
    { title: 'Backup dos apps', words: 'kopia cópia restaurar agenda destino' },
    { title: 'Chave de recuperação', words: 'senha backup kopia' },
  ] },
  { id: 'atualizar-apps', icon: ArrowUpCircle, admin: true, items: [
    { title: 'Atualizar todos os apps', words: 'versão nova atualizar todos containers lote prévia confirmar backup' },
  ] },
  { id: 'variaveis', icon: KeyRound, admin: true, items: [{ title: 'Chaves e credenciais', words: 'chave credencial token senha api segredo github ver alterar' }, { title: 'Endereços na Cloudflare', words: 'token api túnel dns domínio' }, { title: 'Variáveis de ambiente', words: 'env token segredo domínio versão' }] },
  { id: 'avancadas', icon: ArrowDownToLine, admin: true, items: [
    { title: 'Importar de outro servidor', words: 'ssh importar migrar caronte casaos atrio containers docker chave' },
  ] },
  { id: 'administracao', icon: ShieldCheck, admin: true, items: [
    { title: 'Servidor', words: 'nome hostname fuso horário' },
    { title: 'Atualizar host', words: 'apt pacotes debian update atualizações segurança automática sistema' },
    { title: 'Atualizar VerticeLab', words: 'versão release atualizar verticelab painel' },
    { title: 'Certificados e portas', words: 'certificado ssl tls validade traefik portas abertas' },
    { title: 'Conferência de arquivos', words: 'permissões segredos env gravável arquivos dono metadados' },
    { title: 'Tamanho dos logs', words: 'log journald containers registros disco espaço' },
    { title: 'Restos de apps removidos', words: 'órfãos pastas sobras apps removidos espaço stacks' },
    { title: 'O que ocupa o disco', words: 'espaço pastas partição' },
    { title: 'Espaço do Docker', words: 'limpar limpeza imagens cache prune' },
    { title: 'Serviços e logs do sistema', words: 'systemd journal' },
    { title: 'Energia', words: 'reiniciar desligar servidor reboot' },
    { title: 'Registro de ações', words: 'auditoria histórico terminal' },
    { title: 'Voltar ao estado inicial', words: 'reset resetar assistente' },
  ] },
];
