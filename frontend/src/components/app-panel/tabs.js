// Abas do painel lateral do app. Para incluir uma, crie o componente nesta pasta e acrescente uma linha aqui.
// O componente recebe `app` (ver lib/apps.js) e `isAdmin`. Só a aba aberta fica montada.
//   admin: true        só aparece para administradores
//   (a aba Acesso só vale com domínio; https com porta é app aberto pelo IP)
//   show: (app) => …   só aparece quando se aplica; sem ele, vale para todo app com container
import AccessTab from './AccessTab.svelte';
import BackupTab from './BackupTab.svelte';
import ComposeTab from './ComposeTab.svelte';
import ConfigTab from './ConfigTab.svelte';
import LogsTab from './LogsTab.svelte';
import ChartsTab from './ChartsTab.svelte';
import OverviewTab from './OverviewTab.svelte';
import TerminalTab from './TerminalTab.svelte';
import UpdateTab from './UpdateTab.svelte';
import DiagnosisTab from './DiagnosisTab.svelte';

export const TABS = [
  { id: 'geral', label: 'Geral', component: OverviewTab, show: () => true },
  { id: 'diagnostico', label: 'Diagnóstico', component: DiagnosisTab, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'graficos', label: 'Gráficos', component: ChartsTab },
  { id: 'logs', label: 'Logs', component: LogsTab, admin: true },
  { id: 'acesso', label: 'Acesso', component: AccessTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform && app.links.some((c) => /^https:\/\/[^:/]+(\/|$)/.test(c.url)) },
  { id: 'backup', label: 'Backup', component: BackupTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'atualizar', label: 'Atualização', component: UpdateTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'configuracao', label: 'Configuração', component: ConfigTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'yaml', label: 'YAML', component: ComposeTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'terminal', label: 'Terminal', component: TerminalTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
];

const hasContainer = (app) => app.containers.length > 0;

export const tabsFor = (app, isAdmin) => TABS.filter((t) => (isAdmin || !t.admin) && (t.show ?? hasContainer)(app));
