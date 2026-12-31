<script>
  // Celular: cinco abas embaixo e as telas do painel dentro delas. A rota é a mesma do computador.
  import { onMount } from 'svelte';
  import BrandMark from '../../components/BrandMark.svelte';
  import { Activity, Bell, ChevronLeft, LayoutDashboard, LayoutGrid, Monitor, MoreHorizontal, Search, ShoppingBag } from 'lucide-svelte';
  import { activeRoute, searchOpen, themeState } from '../store.js';
  import { isAdmin } from '../../lib/live.js';
  import { notifications, unread } from '../../lib/notifications.js';
  import Screen from '../Screen.svelte';
  import OverviewView from '../views/OverviewView.svelte';
  import AlertBanner from '../components/AlertBanner.svelte';
  import NotificationsPanel from '../components/NotificationsPanel.svelte';
  import MobileApps from './MobileApps.svelte';
  import MobileMore from './MobileMore.svelte';

  const TABS = [
    { id: 'inicio', label: 'Visão Geral', icon: LayoutDashboard, screen: OverviewView },
    { id: 'apps', label: 'Apps', icon: LayoutGrid, screen: MobileApps },
    { id: 'loja', label: 'Loja', icon: ShoppingBag, screen: Screen, admin: true },
    { id: 'operacao', label: 'Operação', icon: Activity, screen: Screen },
    { id: 'mais', label: 'Mais', icon: MoreHorizontal, screen: MobileMore },
  ];

  $: tabs = TABS.filter((t) => !t.admin || $isAdmin);
  $: tab = TABS.find((t) => t.id === $activeRoute);
  // Telas sem aba própria (Arquivos, Histórico, Aparência, Configurações) ficam dentro de Mais.
  // Detalhe do app (gitops) é filho de Apps: a barra marca Apps e o voltar leva a Apps.
  $: parent = $activeRoute === 'gitops' ? 'apps' : 'mais';
  $: currentTab = tab?.id ?? parent;
  $: alertCount = $notifications.filter((n) => n.level === 'alerta').length;
  let bellOpen = false;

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
    // Apps e Mais só existem no celular.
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
          <span class="m-sub">HOMELAB</span>
        </span>
      </button>
    {:else}
      <button type="button" class="m-back" on:click={() => activeRoute.set(parent)}><ChevronLeft size={18} /> {parent === 'apps' ? 'Apps' : 'Mais'}</button>
    {/if}
    <div class="m-head-btns">
      {#if $themeState.mobilePreview}
        <button type="button" class="m-icon-btn" on:click={exitPreview} title="Voltar ao Desktop" aria-label="Voltar ao Desktop"><Monitor size={18} /></button>
      {/if}
      <button type="button" class="m-icon-btn" aria-label="Buscar" on:click={() => searchOpen.set(true)}><Search size={18} /></button>
      <button type="button" class="m-icon-btn" aria-label="Notificações" on:click={() => { bellOpen = !bellOpen; }}>
        <Bell size={18} />
        {#if $unread.length}<span class="m-count">{$unread.length > 9 ? '9+' : $unread.length}</span>{/if}
      </button>
    </div>
  </header>

  <AlertBanner />

  <main class="m-content">
    <svelte:component this={tab?.screen ?? Screen} />
  </main>

  <NotificationsPanel open={bellOpen} onClose={() => { bellOpen = false; }} />

  <nav class="m-bottom-nav vl-raised" aria-label="Navegação">
    {#each tabs as t (t.id)}
      <button type="button" class="m-tab" class:active={currentTab === t.id} aria-current={currentTab === t.id ? 'page' : undefined} on:click={() => activeRoute.set(t.id)}>
        <span class="m-tab-icon">
          <svelte:component this={t.icon} size={19} />
          {#if t.id === 'operacao' && alertCount}<span class="m-dot"></span>{/if}
        </span>
        <span>{t.label}</span>
      </button>
    {/each}
  </nav>
</div>

<style>
  .mobile-shell { max-width: 720px; margin: 0 auto; min-height: 100vh; display: flex; flex-direction: column; padding: calc(10px + env(safe-area-inset-top, 0px)) 0 calc(92px + env(safe-area-inset-bottom, 0px)); gap: 10px; background: transparent; /* [C14] papel de parede e véu aparecem atrás dos painéis */ }
  .m-header { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 52px; padding: 0 14px; border-bottom: 1px solid var(--vl-border); }
  .m-brand, .m-back { display: flex; align-items: center; padding: 0; border: 0; background: none; color: var(--vl-text); font: inherit; text-align: left; cursor: pointer; }
  .m-brand { gap: 10px; }
  .m-back { gap: 4px; min-height: 44px; padding-right: 12px; font-size: 15px; font-weight: 600; }
  .m-logo { width: 32px; height: 32px; display: grid; place-items: center; color: var(--vl-accent); }
  .m-title, .m-sub { display: block; }
  .m-title { font-weight: 700; font-size: 16px; }
  .m-sub { font-size: 9px; font-weight: 700; letter-spacing: .1em; color: var(--vl-text-muted); }
  .m-head-btns { display: flex; gap: 8px; }
  .m-icon-btn { position: relative; width: 44px; height: 44px; border-radius: 50%; border: 1px solid var(--vl-border); background: var(--vl-surface); color: var(--vl-text); display: grid; place-items: center; cursor: pointer; }
  .m-count { position: absolute; top: -3px; right: -3px; min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--vl-accent); color: var(--vl-on-accent); font-size: 11px; font-weight: 700; line-height: 18px; text-align: center; }
  .m-content { padding: 0 10px; display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .m-content > :global(.overview) { padding: 8px 0 18px; }
  /* Fundo sólido: o conteúdo rola por baixo da barra. */
  .m-bottom-nav { position: fixed; bottom: calc(10px + env(safe-area-inset-bottom, 0px)); left: 50%; transform: translateX(-50%); width: calc(100% - 24px); max-width: 576px; display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); padding: 5px 4px; border: 1px solid var(--vl-border-strong); border-radius: 18px; box-shadow: var(--vl-shadow); z-index: 50; background: var(--vl-raised); }
  .m-tab { min-height: 48px; background: transparent; border: 0; color: var(--vl-text-muted); display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; font: inherit; font-size: 11px; padding: 2px; cursor: pointer; }
  .m-tab { border-radius: 13px; } .m-tab.active { color: var(--vl-text); font-weight: 700; background: #1a222e; } .m-tab.active .m-tab-icon { color: var(--vl-accent); }
  .m-tab-icon { position: relative; display: grid; }
  .m-dot { position: absolute; top: -2px; right: -4px; width: 8px; height: 8px; border-radius: 50%; background: var(--vl-accent); }
  button:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: 2px; }
</style>
