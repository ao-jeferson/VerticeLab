<script>
  // Tela da rota atual, a mesma no computador e no celular.
  import { activeRoute, gitopsApp } from './store.js';
  import HomeView from './views/HomeView.svelte';
  import GitOpsView from './views/GitOpsView.svelte';
  import StoreView from './views/StoreView.svelte';
  import FilesView from './views/FilesView.svelte';
  import OperationView from './views/OperationView.svelte';
  import HistoryView from './views/HistoryView.svelte';
  import AppearanceView from './views/AppearanceView.svelte';
  import GenericTemplatesView from './views/GenericTemplatesView.svelte';
  import SettingsView from './views/SettingsView.svelte';
  import LoginView from './views/LoginView.svelte';

  function openGitops(name) {
    gitopsApp.set(name);
    activeRoute.set('gitops');
  }
</script>

{#if $activeRoute === 'gitops'}
  <GitOpsView />
{:else if $activeRoute === 'loja'}
  <StoreView onOpenApps={openGitops} />
{:else if $activeRoute === 'arquivos'}
  <FilesView />
{:else if $activeRoute === 'operacao'}
  <OperationView />
{:else if $activeRoute === 'historico'}
  <HistoryView />
{:else if $activeRoute === 'configuracoes'}
  <SettingsView />
{:else if $activeRoute === 'aparencia'}
  <AppearanceView />
{:else if $activeRoute === 'uikit'}
  <GenericTemplatesView />
{:else if $activeRoute === 'login'}
  <LoginView />
{:else}
  <HomeView />
{/if}
