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
  { id: 'geral', labelKey: 'ap.tab.overview', component: OverviewTab, show: () => true },
  { id: 'diagnostico', labelKey: 'ap.tab.diagnosis', component: DiagnosisTab, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'graficos', labelKey: 'ap.tab.charts', component: ChartsTab },
  { id: 'logs', labelKey: 'ap.tab.logs', component: LogsTab, admin: true },
  { id: 'acesso', labelKey: 'ap.tab.access', component: AccessTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform && app.links.some((c) => /^https:\/\/[^:/]+(\/|$)/.test(c.url)) },
  { id: 'backup', labelKey: 'ap.tab.backup', component: BackupTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'atualizar', labelKey: 'ap.tab.update', component: UpdateTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'configuracao', labelKey: 'ap.tab.config', component: ConfigTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'yaml', labelKey: 'ap.tab.yaml', component: ComposeTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
  { id: 'terminal', labelKey: 'ap.tab.terminal', component: TerminalTab, admin: true, show: (app) => app.containers.length > 0 && !app.platform },
];

const hasContainer = (app) => app.containers.length > 0;

export const tabsFor = (app, isAdmin) => TABS.filter((t) => (isAdmin || !t.admin) && (t.show ?? hasContainer)(app));
