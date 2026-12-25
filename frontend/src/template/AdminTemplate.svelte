<script>
  import { onMount } from 'svelte';
  import './template.css';
  import { themeState, activeRoute, WALLPAPERS } from './store.js';
  import Sidebar from './components/Sidebar.svelte';
  import Topbar from './components/Topbar.svelte';
  import HomeView from './views/HomeView.svelte';
  import GitOpsView from './views/GitOpsView.svelte';
  import OperationView from './views/OperationView.svelte';
  import AppearanceView from './views/AppearanceView.svelte';
  import GenericTemplatesView from './views/GenericTemplatesView.svelte';
  import LoginView from './views/LoginView.svelte';
  import MobileShell from './mobile/MobileShell.svelte';

  let isSmallScreen = false;

  onMount(() => {
    const mq = window.matchMedia('(max-width: 768px)');
    isSmallScreen = mq.matches;
    const handler = (e) => (isSmallScreen = e.matches);
    mq.addEventListener('change', handler);
    return () => mq.removeEventListener('change', handler);
  });

  $: currentWp = WALLPAPERS.find((w) => w.id === $themeState.wallpaperId) || WALLPAPERS[0];
  $: showMobile = isSmallScreen || $themeState.mobilePreview;
  $: styleVars = [
    `--vl-accent: ${$themeState.accent}`,
    `--vl-accent-soft: ${$themeState.accent}26`,
    `--vl-blur: ${$themeState.blur}px`,
    `--vl-panel-alpha: ${$themeState.transparency / 100}`,
  ].join('; ');
</script>

<div
  class="vl-root"
  data-theme={$themeState.mode}
  style={styleVars}
>
  {#if currentWp.url}
    <div
      class="vl-wallpaper"
      style="background-image: url({currentWp.url})"
    ></div>
  {/if}
  <div class="vl-backdrop"></div>

  {#if showMobile}
    <MobileShell />
  {:else}
    <div class="desktop-layout">
      <Sidebar />
      <div class="main-area">
        <Topbar />
        <main class="content">
          {#if $activeRoute === 'inicio'}
            <HomeView />
          {:else if $activeRoute === 'gitops'}
            <GitOpsView />
          {:else if $activeRoute === 'operacao'}
            <OperationView />
          {:else if $activeRoute === 'aparencia'}
            <AppearanceView />
          {:else if $activeRoute === 'uikit'}
            <GenericTemplatesView />
          {:else if $activeRoute === 'login'}
            <LoginView />
          {/if}
        </main>
      </div>
    </div>
  {/if}
</div>

<style>
  .vl-root {
    min-height: 100vh;
    position: relative;
    color: var(--vl-text);
    background: var(--vl-bg);
  }

  .vl-wallpaper {
    position: fixed;
    inset: 0;
    background-size: cover;
    background-position: center;
    z-index: 0;
  }

  .vl-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(15, 17, 21, 0.45);
    z-index: 0;
  }

  [data-theme='light'] .vl-backdrop {
    background: rgba(238, 241, 245, 0.35);
  }

  .desktop-layout,
  :global(.mobile-shell) {
    position: relative;
    z-index: 1;
  }

  .desktop-layout {
    display: flex;
    gap: 16px;
    padding: 12px;
    max-width: 1600px;
    margin: 0 auto;
  }

  .main-area {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }

  .content {
    flex: 1;
  }
</style>
