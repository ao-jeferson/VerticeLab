// Abas do painel lateral do app. Para incluir uma, crie o componente nesta pasta e acrescente uma linha aqui.
// O componente recebe `app` (ver lib/apps.js) e `isAdmin`. Só a aba aberta fica montada.
//   admin: true        só aparece para administradores
//   show: (app) => …   só aparece quando se aplica; sem ele, vale para todo app com container
import LogsTab from './LogsTab.svelte';
import OverviewTab from './OverviewTab.svelte';

export const TABS = [
  { id: 'geral', label: 'Geral', component: OverviewTab, show: () => true },
  { id: 'logs', label: 'Logs', component: LogsTab },
];

const hasContainer = (app) => app.containers.length > 0;

export const tabsFor = (app, isAdmin) => TABS.filter((t) => (isAdmin || !t.admin) && (t.show ?? hasContainer)(app));
