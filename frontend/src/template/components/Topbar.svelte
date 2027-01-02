<script>
  import { onDestroy, onMount } from 'svelte';
  import { Bell, LogOut, Moon, RefreshCw, Search, Sun } from 'lucide-svelte';
  import BrandMark from '../../components/BrandMark.svelte';
  import NotificationsPanel from './NotificationsPanel.svelte';
  import { TOP_TABS, topTabsFor, moduleTabsFor, accountFor, activeNavId } from '../nav.js';
  import { moduleForRoute } from '../../lib/shell-layout.js';
  import { placeForRoute, systemTabFor } from '../../lib/redesenho-nav.js';
  import { logout } from '../../lib/logout.js';
  import { activeRoute, hostDetail, searchOpen, settingsSection, themeState } from '../store.js';
  import { alerts, containers, me, system } from '../../lib/live.js';
  import { groupAlerts } from '../../lib/alerts.js';
  import { notifications, unread } from '../../lib/notifications.js';
  import { t, locale } from '../../lib/i18n.js';

  const isMac = /Mac|iPhone|iPad/.test(navigator.platform);
  let now = new Date();
  let timer;
  let bellOpen = false;
  let accountOpen = false;

  onMount(() => { timer = setInterval(() => { now = new Date(); }, 30000); });
  onDestroy(() => clearInterval(timer));

  $: alertCount = groupAlerts($alerts.data?.alerts ?? []).length;
  $: unreadCount = $unread.length;
  $: current = activeNavId($activeRoute, $settingsSection);
  $: modulos = $themeState.shell === 'modulos';
  $: redesenho = $themeState.shell === 'redesenho';
  // Titulo da tela no redesenho: o lugar (ou a aba do Sistema) aberto.
  $: placeTitleKey = {
    inicio: 'nav.home', apps: 'nav.gitops', loja: 'nav.store',
    arquivos: 'nav.files', sistema: 'nav.group.system',
  }[placeForRoute($activeRoute, $settingsSection)] ?? 'rd.alerts.title';
  $: tabTitleKey = {
    resumo: 'rd.tab.resumo', operacao: 'nav.ops', hosts: 'nav.hosts',
    backups: 'nav.backups', rede: 'nav.networkDomain', ia: 'nav.aiHades',
    configuracoes: 'nav.settings',
  }[systemTabFor($activeRoute, $settingsSection)];
  $: currentModule = moduleForRoute($activeRoute, $settingsSection);
  $: initials = ($me.data?.username ?? '?').slice(0, 2).toUpperCase();
  $: dateLabel = now.toLocaleDateString($locale, { day: '2-digit', month: '2-digit', year: 'numeric' });
  $: timeLabel = now.toLocaleTimeString($locale, { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  $: zoneLabel = new Intl.DateTimeFormat($locale, { timeZoneName: 'short' }).formatToParts(now)
    .find((p) => p.type === 'timeZoneName')?.value ?? '';

  function go(item) {
    accountOpen = false;
    bellOpen = false;
    if (item.admin && $me.data?.role !== 'admin' && item.fallback) {
      activeRoute.set(item.fallback);
      return;
    }
    if (item.section) settingsSection.set(item.section);
    activeRoute.set(item.route ?? item.id);
    if (item.detail) hostDetail.set(item.detail);
  }

  function refresh() {
    system.refresh();
    containers.refresh();
    alerts.refresh();
  }
</script>

{#if redesenho}
<header class="topbar redesenho">
  <div class="page-title">
    <h1>{$t(placeTitleKey)}{#if tabTitleKey}<span class="title-sep">·</span>{$t(tabTitleKey)}{/if}</h1>
  </div>
  <button type="button" class="search-box" aria-keyshortcuts="Control+K Meta+K" on:click={() => searchOpen.set(true)}>
    <Search size={15} />
    <span>{$t('rd.search')}</span>
    <kbd>{isMac ? '⌘K' : 'Ctrl K'}</kbd>
  </button>
  <div class="top-actions">
    <button type="button" class="icon-btn" aria-label={$t('nav.notifications')} title={$t('nav.notifications')} on:click={() => { bellOpen = !bellOpen; accountOpen = false; }}>
      <Bell size={17} />
      {#if unreadCount}<span class="bell-count">{unreadCount > 9 ? '9+' : unreadCount}</span>{/if}
    </button>
    <button
      type="button"
      class="icon-btn"
      aria-label={$t('rd.theme.toggle')}
      title={$t('rd.theme.toggle')}
      on:click={() => themeState.update((s) => ({ ...s, mode: s.mode === 'dark' ? 'light' : 'dark' }))}
    >
      {#if $themeState.mode === 'dark'}<Sun size={17} />{:else}<Moon size={17} />{/if}
    </button>
  </div>
</header>
{:else}
<header class="topbar">
  <button type="button" class="brand" aria-label={$t('top.brandAria')} on:click={() => go(TOP_TABS[0])}>
    <span class="brand-mark"><BrandMark size={25} /></span>
    <span class="brand-name">Vertice<span>Lab</span></span>
    <span class="homelab-badge">HOMELAB</span>
  </button>

  <nav class="top-tabs" class:modulos aria-label={$t('top.mainSections')}>
    {#if modulos}
      {#each moduleTabsFor($me.data?.role) as tab (tab.id)}
        <button
          type="button"
          class:active={currentModule === tab.id}
          aria-current={currentModule === tab.id ? 'page' : undefined}
          on:click={() => go(tab)}
        ><svelte:component this={tab.icon} size={16} /><span>{$t(tab.labelKey)}</span></button>
      {/each}
    {:else}
      {#each topTabsFor($me.data?.role) as tab (tab.id)}
        <button
          type="button"
          class:active={current === tab.id}
          aria-current={current === tab.id ? 'page' : undefined}
          on:click={() => go(tab)}
        >{$t(tab.labelKey)}</button>
      {/each}
    {/if}
  </nav>

  <button type="button" class="search-box" aria-keyshortcuts="Control+K Meta+K" on:click={() => searchOpen.set(true)}>
    <Search size={15} />
    <span>{$t('top.searchHost')}</span>
    <kbd>{isMac ? '⌘K' : 'Ctrl K'}</kbd>
  </button>

  <div class="top-actions">
    <button type="button" class="icon-btn" aria-label={$t('nav.notifications')} title={$t('nav.notifications')} on:click={() => { bellOpen = !bellOpen; accountOpen = false; }}>
      <Bell size={17} />
      {#if unreadCount}<span class="bell-count">{unreadCount > 9 ? '9+' : unreadCount}</span>{/if}
    </button>
    <button type="button" class="icon-btn" aria-label={$t('top.refreshData')} title={$t('top.refreshData')} on:click={refresh}>
      <RefreshCw size={16} />
    </button>
    <button
      type="button"
      class="system-state"
      class:attention={alertCount > 0 || $system.error}
      on:click={() => activeRoute.set('operacao')}
      title={$t('top.openOps')}
    >
      <span class="vl-dot {$system.error ? 'vl-dot-red' : alertCount ? 'vl-dot-amber' : 'vl-dot-green'}"></span>
      <span>{$system.error ? $t('top.hostNoResponse') : alertCount ? `${alertCount} ${alertCount === 1 ? $t('top.alertActive') : $t('top.alertsActive')}` : $t('top.allSystems')}</span>
    </button>
    <div class="clock" aria-label={$t('top.currentDateTime')}>
      <span>{dateLabel}</span>
      <strong>{timeLabel}</strong>
      <small>{zoneLabel}</small>
    </div>
    <div class="account-wrap">
      <button
        type="button"
        class="avatar"
        aria-haspopup="menu"
        aria-expanded={accountOpen}
        aria-label={$t('top.accountMenu')}
        title={$me.data?.username ?? $t('top.account')}
        on:click={() => { accountOpen = !accountOpen; bellOpen = false; }}
      >
        {initials}
        <span class="presence" class:attention={alertCount > 0}></span>
      </button>
      {#if accountOpen}
        <div class="account-menu" role="menu">
          <div class="account-head">
            <strong>{$me.data?.username ?? '—'}</strong>
            <span>{$me.data?.role === 'admin' ? $t('role.admin') : $t('role.user')}</span>
          </div>
          {#each accountFor($me.data?.role) as item (item.id)}
            <button type="button" role="menuitem" on:click={() => go(item)}>
              <svelte:component this={item.icon} size={16} />
              <span>{$t(item.labelKey)}</span>
            </button>
          {/each}
          <button type="button" role="menuitem" class="sign-out" on:click={logout}>
            <LogOut size={16} />
            <span>{$t('rd.account.signOut')}</span>
          </button>
        </div>
      {/if}
    </div>
  </div>
</header>
{/if}

<NotificationsPanel open={bellOpen} onClose={() => { bellOpen = false; }} />

<style>
  .topbar.redesenho {
    align-items: center;
    background: var(--vl-surface-solid);
    backdrop-filter: none;
    -webkit-backdrop-filter: none;
  }
  .page-title { flex: 1; min-width: 0; }
  .topbar.redesenho .search-box { width: 340px; }
  .page-title h1 {
    margin: 0; font-size: 18px; font-weight: 700; letter-spacing: -.02em;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .title-sep { margin: 0 8px; color: var(--vl-text-dim); font-weight: 400; }
  .account-menu button.sign-out { color: var(--vl-red); }
  .topbar {
    position: relative;
    z-index: 30;
    min-height: 64px;
    display: flex;
    align-items: stretch;
    gap: 10px;
    padding: 0 14px;
    border-bottom: 1px solid var(--vl-border);
    background: var(--vl-raised);
    backdrop-filter: blur(var(--vl-blur));
    -webkit-backdrop-filter: blur(var(--vl-blur));
    color: var(--vl-text);
  }
  .brand {
    flex: none; display: flex; align-items: center; gap: 9px;
    padding: 0; border: 0; background: none; color: inherit; font: inherit; cursor: pointer;
  }
  .brand-mark { color: var(--vl-accent); display: grid; place-items: center; }
  .brand-name { font-size: 20px; font-weight: 750; letter-spacing: -.035em; white-space: nowrap; }
  .brand-name span { color: var(--vl-accent); }
  .homelab-badge {
    padding: 3px 6px; border: 1px solid var(--vl-border-strong); border-radius: 4px;
    color: var(--vl-text-muted); font-size: 9px; font-weight: 700; letter-spacing: .08em;
  }
  .top-tabs { flex: 1; min-width: 0; display: flex; align-items: stretch; justify-content: center; gap: 2px; overflow-x: auto; scrollbar-width: none; }
  .top-tabs::-webkit-scrollbar { display: none; }
  .top-tabs button {
    position: relative; flex: none; padding: 0 5px; border: 0; background: none;
    color: var(--vl-text-muted); font: inherit; font-size: 12.5px; font-weight: 550; cursor: pointer;
  }
  .top-tabs.modulos button { display: inline-flex; align-items: center; gap: 7px; padding: 0 10px; }
  .top-tabs.modulos button.active :global(.lucide) { color: var(--vl-accent); }
  .top-tabs button:hover { color: var(--vl-text); }
  .top-tabs button.active { color: var(--vl-text); font-weight: 700; }
  .top-tabs button.active::after {
    content: ''; position: absolute; left: 12px; right: 12px; bottom: 0; height: 2px;
    border-radius: 2px 2px 0 0; background: var(--vl-accent);
    box-shadow: 0 3px 0 rgba(225, 29, 72, .28);
  }
  .search-box {
    align-self: center; flex: none; width: 300px; height: 38px;
    display: flex; align-items: center; gap: 9px; padding: 0 11px;
    border: 1px solid var(--vl-border-strong); border-radius: 7px;
    background: var(--vl-inset); color: var(--vl-text-muted); font: inherit; font-size: 12px; cursor: pointer;
  }
  .search-box span { flex: 1; min-width: 0; text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .search-box kbd {
    padding: 2px 6px; border: 1px solid var(--vl-border); border-radius: 4px;
    background: var(--vl-surface-hover); color: var(--vl-text-muted); font-size: 10px;
  }
  .top-actions { flex: none; display: flex; align-items: center; gap: 7px; }
  .icon-btn {
    position: relative; width: 36px; height: 36px; display: grid; place-items: center;
    border: 0; border-radius: 50%; background: transparent; color: var(--vl-text-muted); cursor: pointer;
  }
  .icon-btn:hover { background: var(--vl-surface-hover); color: var(--vl-text); }
  .bell-count {
    position: absolute; top: 1px; right: 0; min-width: 16px; height: 16px; padding: 0 4px;
    display: grid; place-items: center; border-radius: 999px;
    background: var(--vl-accent); color: white; font-size: 9px; font-weight: 800;
  }
  .system-state {
    height: 36px; display: inline-flex; align-items: center; gap: 8px; padding: 0 12px;
    border: 1px solid var(--vl-border-strong); border-radius: 7px;
    background: var(--vl-inset); color: var(--vl-text); font: inherit; font-size: 12px; font-weight: 600; cursor: pointer;
    white-space: nowrap;
  }
  .system-state.attention { border-color: rgba(245, 158, 11, .45); color: #fcd34d; }
  .clock { display: grid; justify-items: end; line-height: 1.15; color: var(--vl-text-muted); font-size: 10px; white-space: nowrap; }
  .clock strong { color: var(--vl-text); font-size: 12px; font-variant-numeric: tabular-nums; }
  .clock small { font-size: 9px; }
  .account-wrap { position: relative; }
  .avatar {
    position: relative; width: 38px; height: 38px; border: 1px solid var(--vl-border-strong);
    border-radius: 50%; background: #1b2430; color: var(--vl-text);
    font: inherit; font-size: 12px; font-weight: 750; cursor: pointer;
  }
  .presence {
    position: absolute; right: 0; bottom: 1px; width: 9px; height: 9px;
    border: 2px solid var(--vl-raised); border-radius: 50%; background: var(--vl-green);
  }
  .presence.attention { background: var(--vl-amber); }
  .account-menu {
    position: absolute; top: calc(100% + 10px); right: 0; width: 230px; padding: 6px;
    border: 1px solid var(--vl-border-strong); border-radius: 10px;
    background: var(--vl-surface-solid); box-shadow: var(--vl-shadow-overlay); z-index: 45;
  }
  .account-head { padding: 9px 10px 11px; border-bottom: 1px solid var(--vl-border); margin-bottom: 5px; }
  .account-head strong, .account-head span { display: block; }
  .account-head span { margin-top: 2px; color: var(--vl-text-muted); font-size: 11px; }
  .account-menu button {
    width: 100%; min-height: 40px; display: flex; align-items: center; gap: 10px;
    padding: 8px 10px; border: 0; border-radius: 7px; background: transparent;
    color: var(--vl-text-muted); font: inherit; font-size: 13px; text-align: left; cursor: pointer;
  }
  .account-menu button:hover { background: var(--vl-surface-hover); color: var(--vl-text); }
  @media (max-width: 1500px) {
    .clock { display: none; }
    .search-box { width: 240px; }
    .top-tabs button { padding-inline: 9px; }
  }
  @media (max-width: 1220px) {
    .homelab-badge, .system-state span:last-child { display: none; }
    .system-state { width: 36px; padding: 0; justify-content: center; }
    .search-box { width: 190px; }
  }
</style>
