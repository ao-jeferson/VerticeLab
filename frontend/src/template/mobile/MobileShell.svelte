<script>
  // Celular v3 (mockups aprovados 31/12/2026): cinco abas embaixo, telas
  // compactas próprias do celular e as demais telas do painel dentro de Mais.
  import { onMount } from 'svelte';
  import BrandMark from '../../components/BrandMark.svelte';
  import { Activity, Bell, ChevronLeft, FolderOpen, Gauge, Home, LayoutGrid, Monitor, Moon, MoreHorizontal, Search, Server, ShoppingBag, Sun } from 'lucide-svelte';
  import { activeRoute, searchOpen, settingsSection, themeState } from '../store.js';
  import { placeForRoute } from '../../lib/redesenho-nav.js';
  import AccountMenu from '../components/AccountMenu.svelte';
  import { isAdmin, me, system } from '../../lib/live.js';
  import { notifications, unread } from '../../lib/notifications.js';
  import { t } from '../../lib/i18n.js';
  import Screen from '../Screen.svelte';
  import NotificationsPanel from '../components/NotificationsPanel.svelte';
  import MobileHome from './MobileHome.svelte';
  import MobileApps from './MobileApps.svelte';
  import MobileStore from './MobileStore.svelte';
  import MobileOperation from './MobileOperation.svelte';
  import MobileMore from './MobileMore.svelte';

  $: TABS = [
    { id: 'inicio-apps', label: 'Home', icon: LayoutGrid, screen: Screen },
    { id: 'apps', label: $t('nav.gitops'), icon: LayoutGrid, screen: MobileApps },
    { id: 'loja', label: $t('nav.store'), icon: ShoppingBag, screen: MobileStore, admin: true },
    { id: 'operacao', label: $t('nav.ops'), icon: Activity, screen: MobileOperation },
    { id: 'mais', label: $t('nav.more'), icon: MoreHorizontal, screen: MobileMore },
  ];

  $: redesenho = $themeState.shell === 'redesenho';
  // Redesenho no celular: a mesma barra de 5 lugares, embaixo.
  $: PLACE_TABS = [
    { id: 'inicio', label: $t('nav.home'), icon: Home, route: 'inicio-apps' },
    { id: 'apps', label: $t('nav.gitops'), icon: LayoutGrid, route: 'apps' },
    { id: 'loja', label: $t('nav.store'), icon: ShoppingBag, route: 'loja', admin: true },
    { id: 'arquivos', label: $t('nav.files'), icon: FolderOpen, route: 'arquivos', admin: true },
    { id: 'sistema', label: $t('nav.group.system'), icon: Server, route: 'inicio' },
  ];
  $: placeTabs = PLACE_TABS.filter((tab) => !tab.admin || $isAdmin);
  $: currentPlace = placeForRoute($activeRoute, $settingsSection);

  $: tabs = TABS.filter((tab) => !tab.admin || $isAdmin);
  $: tab = TABS.find((item) => item.id === $activeRoute);
  // Telas sem aba própria ficam dentro de Mais; detalhe do app é filho de Apps.
  $: parent = $activeRoute === 'gitops' ? 'apps' : 'mais';
  $: currentTab = tab?.id ?? parent;
  $: alertCount = $notifications.filter((n) => n.level === 'alerta').length;
  $: hostTag = ($system.data?.hostname || 'HOMELAB').toUpperCase();
  $: initial = ($me.data?.username || '?').slice(0, 1).toUpperCase();
  let bellOpen = false;
  let accountOpen = false;

  onMount(() => {
    // No redesenho quem manda no historico e o hash real (AdminTemplate).
    if ($themeState.shell === 'redesenho') return;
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
    if (tab && tab.screen !== MobileHome) activeRoute.set(tab.id);
    themeState.update((s) => ({ ...s, mobilePreview: false }));
  }
</script>

<div class="mobile-shell">
  <header class="m-header">
    {#if redesenho}
      <span class="m-place-title">{placeTabs.find((p) => p.id === currentPlace)?.label ?? $t('rd.alerts.title')}</span>
      <div class="m-head-btns">
        {#if $themeState.mobilePreview}
          <button type="button" class="m-icon-btn" on:click={exitPreview} title={$t('mobile.desktop')} aria-label={$t('mobile.desktop')}><Monitor size={18} /></button>
        {/if}
        <button type="button" class="m-icon-btn" aria-label={$t('mobile.search')} on:click={() => searchOpen.set(true)}><Search size={19} /></button>
        <button type="button" class="m-icon-btn" aria-label={$t('mobile.notifications')} on:click={() => { bellOpen = !bellOpen; accountOpen = false; }}>
          <Bell size={19} />
          {#if $unread.length}<span class="m-count">{$unread.length > 9 ? '9+' : $unread.length}</span>{/if}
        </button>
        <button type="button" class="m-icon-btn" aria-label={$t('rd.theme.toggle')} on:click={() => themeState.update((s) => ({ ...s, mode: s.mode === 'dark' ? 'light' : 'dark' }))}>
          {#if $themeState.mode === 'dark'}<Sun size={18} />{:else}<Moon size={18} />{/if}
        </button>
        <span class="m-account-wrap">
          <button type="button" class="m-avatar-btn" aria-haspopup="menu" aria-expanded={accountOpen} aria-label={$t('top.accountMenu')} on:click={() => { accountOpen = !accountOpen; bellOpen = false; }}>{initial}</button>
          <span class="m-account-anchor"><AccountMenu open={accountOpen} onClose={() => { accountOpen = false; }} /></span>
        </span>
      </div>
    {:else}
    {#if tab}
      <button type="button" class="m-brand" aria-label={$t('mobile.goHome')} on:click={() => activeRoute.set('inicio-apps')}>
        <span class="m-logo"><BrandMark size={20} /></span>
        <span class="m-title">VerticeLab</span>
        <span class="m-host-tag">{hostTag}</span>
      </button>
    {:else}
      <button type="button" class="m-back" on:click={() => activeRoute.set(parent)}>
        <ChevronLeft size={18} /> {parent === 'apps' ? $t('nav.gitops') : $t('nav.more')}
      </button>
    {/if}
    <div class="m-head-btns">
      {#if $themeState.mobilePreview}
        <button type="button" class="m-icon-btn" on:click={exitPreview} title={$t('mobile.desktop')} aria-label={$t('mobile.desktop')}><Monitor size={18} /></button>
      {/if}
      <button type="button" class="m-icon-btn" aria-label={$t('mobile.search')} on:click={() => searchOpen.set(true)}><Search size={19} /></button>
      <button type="button" class="m-icon-btn" aria-label={$t('mobile.notifications')} on:click={() => { bellOpen = !bellOpen; }}>
        <Bell size={19} />
        {#if $unread.length}<span class="m-count">{$unread.length > 9 ? '9+' : $unread.length}</span>{/if}
      </button>
      <span class="m-avatar" aria-hidden="true">{initial}</span>
    </div>
    {/if}
  </header>

  <main class="m-content">
    {#if redesenho && $activeRoute === 'apps'}
      <MobileApps />
    {:else if redesenho && $activeRoute === 'loja'}
      <MobileStore />
    {:else if redesenho}
      <Screen />
    {:else}
      <svelte:component this={tab?.screen ?? Screen} />
    {/if}
  </main>

  <NotificationsPanel open={bellOpen} onClose={() => { bellOpen = false; }} />

  <nav class="m-bottom-nav" aria-label={redesenho ? $t('rd.nav.aria') : $t('mobile.nav')}>
    {#if redesenho}
      {#each placeTabs as item (item.id)}
        <button type="button" class="m-tab" class:active={currentPlace === item.id} aria-current={currentPlace === item.id ? 'page' : undefined} on:click={() => activeRoute.set(item.route)}>
          <span class="m-tab-icon"><svelte:component this={item.icon} size={20} /></span>
          <span>{item.label}</span>
        </button>
      {/each}
    {:else}
    {#each tabs as item (item.id)}
      <button type="button" class="m-tab" class:active={currentTab === item.id} aria-current={currentTab === item.id ? 'page' : undefined} on:click={() => activeRoute.set(item.id)}>
        <span class="m-tab-icon">
          <svelte:component this={item.icon} size={20} />
          {#if item.id === 'operacao' && alertCount}<span class="m-dot"></span>{/if}
        </span>
        <span>{item.label}</span>
      </button>
    {/each}
    {/if}
  </nav>
</div>

<style>
  /* Fundo escuro sólido do mockup v3; romã só em ação/seleção, verde só operacional. */
  .mobile-shell {
    --mv-bg: #0b0e14; --mv-card: #11161f; --mv-border: #1e2635; --mv-border-strong: #283144;
    --mv-text: #e8ecf3; --mv-muted: #8b96a9; --mv-dim: #7e8aa0;
    --mv-accent: #d93a42; --mv-accent-soft: rgba(217, 58, 66, .13); --mv-accent-text: #ff8a8f;
    --mv-green: #4ade80; --mv-green-soft: rgba(53, 199, 89, .14);
    --mv-amber: #fbbf24; --mv-amber-soft: rgba(245, 165, 36, .12);
    max-width: 720px; margin: 0 auto; overflow-x: hidden; min-height: 100dvh; display: flex; flex-direction: column;
    padding: env(safe-area-inset-top, 0px) 0 calc(78px + env(safe-area-inset-bottom, 0px));
    gap: 10px; background: var(--mv-bg); color: var(--mv-text);
  }
  .m-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 52px; padding: 0 8px 0 16px; border-bottom: 1px solid var(--mv-border); }
  .m-brand, .m-back { display: flex; align-items: center; min-height: 44px; padding: 0; border: 0; background: none; color: var(--mv-text); font: inherit; text-align: left; cursor: pointer; min-width: 0; }
  .m-brand { gap: 9px; }
  .m-back { gap: 4px; padding-right: 12px; font-size: 15px; font-weight: 600; }
  .m-logo { width: 28px; height: 28px; border-radius: 8px; background: var(--mv-accent); color: #fff; display: grid; place-items: center; flex: none; }
  .m-title { font-weight: 700; font-size: 16px; letter-spacing: -.2px; }
  .m-host-tag { font-size: 10px; letter-spacing: 1.2px; color: var(--mv-muted); border: 1px solid var(--mv-border-strong); padding: 3px 7px; border-radius: 10px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 120px; }
  .m-head-btns { display: flex; align-items: center; gap: 2px; flex: none; }
  .m-icon-btn { position: relative; width: 44px; height: 44px; border-radius: 10px; border: 0; background: none; color: #aeb8c8; display: grid; place-items: center; cursor: pointer; }
  .m-place-title { font-weight: 700; font-size: 17px; letter-spacing: -.2px; padding-left: 2px; }
  .m-account-wrap { position: relative; display: grid; place-items: center; }
  .m-avatar-btn { width: 34px; height: 34px; margin: 0 4px; border: 0; border-radius: 50%; background: #27334d; color: #dbe4f5; display: grid; place-items: center; font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; }
  .m-account-anchor { position: absolute; right: 0; top: calc(100% + 10px); }
  .m-account-anchor :global(.account-menu) { right: 0; top: 0; }
  .m-avatar { width: 30px; height: 30px; margin: 0 6px; border-radius: 50%; background: #27334d; color: #dbe4f5; display: grid; place-items: center; font-size: 13px; font-weight: 700; flex: none; }
  .m-count { position: absolute; top: 2px; right: 2px; min-width: 18px; height: 18px; padding: 0 5px; border-radius: 9px; background: var(--mv-accent); color: #fff; font-size: 11px; font-weight: 700; line-height: 18px; text-align: center; }
  .m-content > :global(*) { min-width: 0; max-width: 100%; }
  .m-content { min-width: 0; max-width: 100vw; overflow-x: hidden; padding: 4px 16px 10px; display: flex; flex-direction: column; gap: 0; min-width: 0; }
  /* Barra inferior compacta, rente à borda, com safe-area: nada cortado atrás dela. */
  .m-bottom-nav {
    position: fixed; left: 0; right: 0; bottom: 0; z-index: 50;
    display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr);
    padding: 6px 8px calc(8px + env(safe-area-inset-bottom, 0px));
    border-top: 1px solid var(--mv-border); background: rgba(13, 17, 24, .98);
  }
  @media (min-width: 721px) {
    .m-bottom-nav { left: 50%; right: auto; transform: translateX(-50%); width: 720px; }
  }
  .m-tab { min-height: 52px; background: transparent; border: 0; border-radius: 10px; color: var(--mv-dim); display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; font: inherit; font-size: 10.5px; font-weight: 600; padding: 4px 2px; cursor: pointer; }
  .m-tab.active { color: var(--mv-accent-text); background: var(--mv-accent-soft); }
  .m-tab-icon { position: relative; display: grid; }
  .m-dot { position: absolute; top: -2px; right: -5px; width: 8px; height: 8px; border-radius: 50%; background: var(--mv-amber); }
  button:focus-visible { outline: 2px solid var(--mv-accent); outline-offset: 2px; }

  /* Peças compartilhadas das telas mobile v3. */
  :global(.mobile-shell .mv-title-row) { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-top: 8px; }
  :global(.mobile-shell .mv-title-row h1) { margin: 0; font-size: 24px; letter-spacing: -.5px; }
  :global(.mobile-shell .mv-sub) { color: var(--mv-muted); font-size: 12.5px; margin-top: 2px; }
  :global(.mobile-shell .mv-card) { background: var(--mv-card); border: 1px solid var(--mv-border); border-radius: 10px; padding: 14px; margin-top: 12px; }
  :global(.mobile-shell .mv-listcard) { background: var(--mv-card); border: 1px solid var(--mv-border); border-radius: 10px; padding: 4px 13px; }
  :global(.mobile-shell .mv-sec) { font-size: 11px; font-weight: 700; letter-spacing: 1.1px; color: var(--mv-dim); text-transform: uppercase; display: flex; justify-content: space-between; align-items: center; margin: 18px 2px 8px; min-height: 24px; }
  :global(.mobile-shell .mv-sec button) { min-height: 40px; padding: 0 4px; border: 0; background: none; color: #6ea8fe; font: inherit; font-size: 12px; font-weight: 600; letter-spacing: 0; text-transform: none; cursor: pointer; }
  :global(.mobile-shell .mv-pill) { font-size: 11px; font-weight: 700; padding: 5px 10px; border-radius: 10px; background: var(--mv-green-soft); color: var(--mv-green); white-space: nowrap; }
  :global(.mobile-shell .mv-pill.amber) { background: var(--mv-amber-soft); color: var(--mv-amber); }
  :global(.mobile-shell .mv-action) { min-height: 40px; font-size: 12.5px; font-weight: 600; color: #f0f3f9; background: #1a2130; border: 1px solid #2a3449; padding: 7px 13px; border-radius: 10px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
  :global(.mobile-shell .mv-row) { display: flex; align-items: center; gap: 11px; width: 100%; min-height: 57px; padding: 9px 2px; border: 0; border-bottom: 1px solid #1a212f; background: none; color: var(--mv-text); font: inherit; text-align: left; cursor: pointer; }
  :global(.mobile-shell .mv-row:last-child) { border-bottom: 0; }
  :global(.mobile-shell .mv-tile) { width: 38px; height: 38px; border-radius: 10px; background: #1a2130; display: grid; place-items: center; flex: none; position: relative; }
  :global(.mobile-shell .mv-name) { font-size: 14.5px; font-weight: 600; letter-spacing: -.1px; overflow-wrap: anywhere; }
  :global(.mobile-shell .mv-domain) { font-size: 12px; color: var(--mv-dim); margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  :global(.mobile-shell .mv-grow) { flex: 1; min-width: 0; }
  :global(.mobile-shell .mv-val) { margin-left: auto; text-align: right; font-size: 12.5px; color: #aeb8c8; flex: none; font-variant-numeric: tabular-nums; }
  :global(.mobile-shell .mv-val b) { color: var(--mv-text); font-size: 13.5px; }
  :global(.mobile-shell .mv-dot) { width: 8px; height: 8px; border-radius: 50%; background: #35c759; flex: none; }
  :global(.mobile-shell .mv-dot.amber) { background: #f5a524; }
  :global(.mobile-shell .mv-dot.gray) { background: #5b6577; }
  :global(.mobile-shell .mv-search) { display: flex; gap: 8px; margin-top: 12px; }
  :global(.mobile-shell .mv-searchbox) { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; background: var(--mv-card); border: 1px solid #232c3e; border-radius: 10px; padding: 0 13px; min-height: 44px; color: var(--mv-dim); }
  :global(.mobile-shell .mv-searchbox input) { flex: 1; min-width: 0; border: 0; background: none; color: var(--mv-text); font: inherit; font-size: 13.5px; outline: none; min-height: 44px; }
  :global(.mobile-shell .mv-filterbtn) { min-height: 44px; background: var(--mv-card); border: 1px solid #232c3e; border-radius: 10px; padding: 10px 13px; color: var(--mv-text); font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
  :global(.mobile-shell .mv-seg) { display: flex; background: var(--mv-card); border: 1px solid var(--mv-border); border-radius: 10px; padding: 3px; margin-top: 10px; }
  :global(.mobile-shell .mv-seg button) { flex: 1; min-height: 40px; text-align: center; font: inherit; font-size: 12.5px; font-weight: 600; color: var(--mv-muted); padding: 7px 2px; border: 0; border-radius: 8px; background: none; cursor: pointer; white-space: nowrap; }
  :global(.mobile-shell .mv-seg button.sel) { background: #2a1620; color: var(--mv-accent-text); }
  :global(.mobile-shell .mv-chips) { display: flex; gap: 7px; margin-top: 11px; overflow-x: auto; padding-bottom: 2px; scrollbar-width: none; }
  :global(.mobile-shell .mv-chip) { min-height: 40px; font: inherit; font-size: 12.5px; font-weight: 600; color: #aeb8c8; border: 1px solid var(--mv-border-strong); background: var(--mv-card); padding: 7px 13px; border-radius: 10px; white-space: nowrap; cursor: pointer; }
  :global(.mobile-shell .mv-chip.sel) { background: #2a1620; border-color: #5b2430; color: var(--mv-accent-text); }
  :global(.mobile-shell .mv-group) { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 44px; margin: 10px 2px 0; padding: 0; border: 0; background: none; font: inherit; font-size: 11px; font-weight: 700; letter-spacing: 1.1px; color: var(--mv-dim); text-transform: uppercase; cursor: pointer; text-align: left; }
  :global(.mobile-shell .mv-count) { background: #1a2130; border: 1px solid var(--mv-border-strong); color: #aeb8c8; border-radius: 10px; padding: 1px 8px; font-size: 11px; letter-spacing: 0; }
  :global(.mobile-shell .mv-group .mv-chev) { margin-left: auto; }
  :global(.mobile-shell .mv-empty) { margin: 12px 2px; font-size: 13px; color: var(--mv-muted); }
  :global(.mobile-shell button:focus-visible) { outline: 2px solid var(--mv-accent); outline-offset: 2px; }
</style>
