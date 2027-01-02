<script>
  // Tela da rota atual, a mesma no computador e no celular.
  // No redesenho, as rotas do Sistema ganham a barra de abas por cima do
  // conteúdo reusado, e Backups/Rede/IA mostram só a seção (sem a coluna de
  // 19 entradas de Configurações duplicando a navegação).
  import { activeRoute, gitopsApp, settingsSection, themeState } from './store.js';
  import { placeForRoute } from '../lib/redesenho-nav.js';
  import SystemTabs from './components/SystemTabs.svelte';
  import HomeView from './views/HomeView.svelte';
  import OverviewView from './views/OverviewView.svelte';
  import GitOpsView from './views/GitOpsView.svelte';
  import AppsView from './views/AppsView.svelte';
  import StoreView from './views/StoreView.svelte';
  import FilesView from './views/FilesView.svelte';
  import OperationView from './views/OperationView.svelte';
  import HistoryView from './views/HistoryView.svelte';
  import AppearanceView from './views/AppearanceView.svelte';
  import SettingsView from './views/SettingsView.svelte';
  import LoginView from './views/LoginView.svelte';
  import MoreView from './views/MoreView.svelte';
  import AlertsView from './views/AlertsView.svelte';
  import HostsView from './views/HostsView.svelte';

  function openGitops(name) {
    gitopsApp.set(name);
    activeRoute.set('gitops');
  }

  $: redesenho = $themeState.shell === 'redesenho';
  $: inSystem = redesenho && placeForRoute($activeRoute, $settingsSection) === 'sistema';
  $: soloSection = redesenho && $activeRoute === 'configuracoes'
    && ['backup', 'rede', 'ia'].includes($settingsSection);
</script>

{#if inSystem}<SystemTabs />{/if}
{#if $activeRoute === 'apps'}
  <AppsView />
{:else if $activeRoute === 'gitops'}
  <GitOpsView />
{:else if $activeRoute === 'loja'}
  <StoreView onOpenApps={openGitops} />
{:else if $activeRoute === 'arquivos'}
  <FilesView />
{:else if $activeRoute === 'operacao'}
  <OperationView />
{:else if $activeRoute === 'historico'}
  <HistoryView />
{:else if $activeRoute === 'mais'}
  <MoreView />
{:else if $activeRoute === 'alertas'}
  <AlertsView />
{:else if $activeRoute === 'sistema-hosts'}
  <HostsView />
{:else if $activeRoute === 'configuracoes'}
  <SettingsView solo={soloSection} />
{:else if $activeRoute === 'aparencia'}
  <AppearanceView />
{:else if $activeRoute === 'login'}
  <LoginView />
{:else if $activeRoute === 'inicio-apps'}
  <HomeView />
{:else}
  <OverviewView />
{/if}
