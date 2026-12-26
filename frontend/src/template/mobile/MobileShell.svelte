<script>
  // Celular: cinco abas embaixo e as telas do painel dentro delas. A rota é a mesma do computador.
  import { onMount } from 'svelte';
  import BrandMark from '../../components/BrandMark.svelte';
  import { Bell, ChevronLeft, Home, LayoutGrid, Monitor, MoreHorizontal, Search, ShoppingBag } from 'lucide-svelte';
  import { activeRoute, searchOpen, themeState } from '../store.js';
  import { isAdmin } from '../../lib/live.js';
  import { notifications } from '../../lib/notifications.js';
  import Screen from '../Screen.svelte';
  import MobileHome from './MobileHome.svelte';
  import MobileApps from './MobileApps.svelte';
  import MobileAlerts from './MobileAlerts.svelte';
  import MobileMore from './MobileMore.svelte';

  const TABS = [
    { id: 'inicio', label: 'Início', icon: Home, screen: MobileHome },
    { id: 'apps', label: 'Apps', icon: LayoutGrid, screen: MobileApps },
    { id: 'loja', label: 'Loja', icon: ShoppingBag, screen: Screen, admin: true },
    { id: 'alertas', label: 'Alertas', icon: Bell, screen: MobileAlerts },
    { id: 'mais', label: 'Mais', icon: MoreHorizontal, screen: MobileMore },
  ];

  $: tabs = TABS.filter((t) => !t.admin || $isAdmin);
  $: tab = TABS.find((t) => t.id === $activeRoute);
  // Telas sem aba própria ficam dentro de Mais.
  $: currentTab = tab?.id ?? 'mais';
  $: alertCount = $notifications.filter((n) => n.level === 'alerta').length;

  // O botão voltar do celular volta de tela em vez de sair do painel.
  onMount(() => {
    history.replaceState({ ...history.state, vlRoute: $activeRoute }, '');
    const stop = activeRoute.subscribe((route) => {
      if (history.state?.vlRoute === route) return;
      history.pushState({ vlRoute: route }, '');
      window.scrollTo(0, 0);
    });
    const back = (e) => e.state?.vlRoute && activeRoute.set(e.state.vlRoute);
    window.addEventListener('popstate', back);
    return () => { stop(); window.removeEventListener('popstate', back); };
  });

  function exitPreview() {
    // Apps, Alertas e Mais só existem no celular.
    if (tab) activeRoute.set(tab.screen === Screen ? tab.id : 'inicio');
    themeState.update((s) => ({ ...s, mobilePreview: false }));
  }
</script>

<div class="mobile-shell">
  <header class="m-header">
    {#if tab}
      <button type="button" class="m-brand" aria-label="Ir para o Início" on:click={() => activeRoute.set('inicio')}>
        <span class="m-logo"><BrandMark size={22} /></span>
        <span>
          <span class="m-title">VerticeLab</span>
          <span class="m-sub">Painel da sua homelab</span>
        </span>
      </button>
    {:else}
      <button type="button" class="m-back" on:click={() => activeRoute.set('mais')}><ChevronLeft size={18} /> Mais</button>
    {/if}
    <div class="m-head-btns">
      {#if $themeState.mobilePreview}
        <button type="button" class="m-icon-btn" on:click={exitPreview} title="Voltar ao Desktop" aria-label="Voltar ao Desktop"><Monitor size={18} /></button>
      {/if}
      <button type="button" class="m-icon-btn" aria-label="Buscar" on:click={() => searchOpen.set(true)}><Search size={18} /></button>
      <button type="button" class="m-icon-btn" aria-label={alertCount ? `Alertas: ${alertCount}` : 'Alertas'} on:click={() => activeRoute.set('alertas')}>
        <Bell size={18} />
        {#if alertCount}<span class="m-count">{alertCount > 99 ? '99+' : alertCount}</span>{/if}
      </button>
    </div>
  </header>

  <main class="m-content">
    <svelte:component this={tab?.screen ?? Screen} />
  </main>

  <nav class="m-bottom-nav" aria-label="Navegação">
    {#each tabs as t (t.id)}
      <button type="button" class="m-tab" class:active={currentTab === t.id} aria-current={currentTab === t.id ? 'page' : undefined} on:click={() => activeRoute.set(t.id)}>
        <span class="m-tab-icon">
          <svelte:component this={t.icon} size={19} />
          {#if t.id === 'alertas' && alertCount}<span class="m-dot"></span>{/if}
        </span>
        <span>{t.label}</span>
      </button>
    {/each}
  </nav>
</div>

<style>
  .mobile-shell { max-width: 600px; margin: 0 auto; min-height: 100vh; display: flex; flex-direction: column; padding: 12px 14px 92px; gap: 12px; }
  .m-header { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 44px; }
  .m-brand, .m-back { display: flex; align-items: center; padding: 0; border: 0; background: none; color: var(--vl-text); font: inherit; text-align: left; cursor: pointer; }
  .m-brand { gap: 10px; }
  .m-back { gap: 4px; min-height: 44px; padding-right: 12px; font-size: 15px; font-weight: 600; }
  .m-logo { width: 32px; height: 32px; border-radius: 9px; background: var(--vl-accent); color: var(--vl-on-accent); display: grid; place-items: center; }
  .m-title, .m-sub { display: block; }
  .m-title { font-weight: 700; font-size: 16px; }
  .m-sub { font-size: 11px; color: var(--vl-text-muted); }
  .m-head-btns { display: flex; gap: 8px; }
  .m-icon-btn { position: relative; width: 44px; height: 44px; border-radius: 50%; border: 1px solid var(--vl-border); background: var(--vl-surface); color: var(--vl-text); display: grid; place-items: center; cursor: pointer; }
  .m-count { position: absolute; top: -3px; right: -3px; min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--vl-accent); color: var(--vl-on-accent); font-size: 11px; font-weight: 700; line-height: 18px; text-align: center; }
  .m-content { padding: 0; display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  /* Fundo sólido: o conteúdo rola por baixo da barra. */
  .m-bottom-nav { position: fixed; bottom: 10px; left: 50%; transform: translateX(-50%); width: calc(100% - 24px); max-width: 576px; display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); padding: 5px 4px; border: 1px solid var(--vl-border-strong); border-radius: 18px; background: var(--vl-surface-solid); box-shadow: var(--vl-shadow); z-index: 50; }
  .m-tab { min-height: 48px; background: transparent; border: 0; color: var(--vl-text-muted); display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; font: inherit; font-size: 11px; padding: 2px; cursor: pointer; }
  .m-tab.active { color: var(--vl-accent-text); font-weight: 600; }
  .m-tab-icon { position: relative; display: grid; }
  .m-dot { position: absolute; top: -2px; right: -4px; width: 8px; height: 8px; border-radius: 50%; background: var(--vl-accent); }
  button:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: 2px; }
</style>
