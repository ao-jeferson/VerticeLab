<script>
  import { Search, Server } from 'lucide-svelte';
  import { sidebarFor, moduleSidebarFor, activeNavId, placeItemsFor } from '../nav.js';
  import { moduleForRoute } from '../../lib/shell-layout.js';
  import { appCount, placeForRoute } from '../../lib/redesenho-nav.js';
  import { activeRoute, hostDetail, searchOpen, settingsSection, themeState } from '../store.js';
  import { alerts, containers, health, installedApps, me, network, system } from '../../lib/live.js';
  import { api } from '../../lib/api.js';
  import { groupAlerts } from '../../lib/alerts.js';
  import { formatUptime } from '../../lib/host.js';
  import BrandMark from '../../components/BrandMark.svelte';
  import AccountMenu from './AccountMenu.svelte';
  import { t } from '../../lib/i18n.js';

  let serverCount = null;
  let serverRequested = false;
  let accountOpen = false;

  async function loadServerCount() {
    if ($me.data?.role !== 'admin' || serverRequested) return;
    serverRequested = true;
    try {
      const result = await api('/api/hosts');
      serverCount = result.hosts?.length ?? null;
    } catch {
      serverCount = null;
    }
  }
  $: if ($me.data?.role === 'admin') loadServerCount();

  $: redesenho = $themeState.shell === 'redesenho';
  $: containerCount = $containers.data?.containers?.length ?? null;
  $: groupedAlerts = groupAlerts($alerts.data?.alerts ?? []);
  $: backupAlert = groupedAlerts.some((a) => a.kind === 'backup');
  $: current = activeNavId($activeRoute, $settingsSection);
  // Layout opcional: a lateral mostra as opções do módulo aberto no topo.
  $: groups = $themeState.shell === 'modulos'
    ? moduleSidebarFor(moduleForRoute($activeRoute, $settingsSection), $me.data?.role)
    : sidebarFor($me.data?.role);
  // Redesenho: uma navegação só, 5 lugares. Contagem de apps derivada da
  // mesma lista da tela Apps; nenhum badge de alerta aqui (contador é o sino).
  $: places = placeItemsFor($me.data?.role);
  $: currentPlace = placeForRoute($activeRoute, $settingsSection);
  $: appsBadge = $installedApps.data ? appCount($installedApps.data) : null;
  $: hostName = $system.data?.hostname || 'Host';
  $: hostAddress = $network.data?.lan_ip || $network.data?.tailscale_ip || '';
  $: online = !!$system.data && !$system.error;
  $: initials = ($me.data?.username ?? '?').slice(0, 2).toUpperCase();
  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform);

  function go(item) {
    if (item.admin && $me.data?.role !== 'admin' && item.fallback) {
      activeRoute.set(item.fallback);
      return;
    }
    if (item.section) settingsSection.set(item.section);
    activeRoute.set(item.route);
    if (item.detail) hostDetail.set(item.detail);
  }
</script>

<aside class="sidebar" class:modulos={$themeState.shell === 'modulos'} class:redesenho aria-label={redesenho ? $t('rd.nav.aria') : $t('sidebar.aria')}>
  {#if redesenho}
    <button type="button" class="brand" aria-label={$t('nav.goHome')} on:click={() => activeRoute.set('inicio-apps')}>
      <span class="brand-mark"><BrandMark size={24} /></span>
      <span class="brand-copy">
        <strong>VerticeLab</strong>
        <small>Hades Tech</small>
      </span>
    </button>
    <button type="button" class="search-btn" aria-keyshortcuts="Control+K Meta+K" on:click={() => searchOpen.set(true)}>
      <Search size={16} />
      <span>{$t('rd.search')}</span>
      <kbd>{isMac ? '⌘K' : 'Ctrl K'}</kbd>
    </button>
    <nav class="nav-scroll places">
      {#each places as place (place.id)}
        <button
          type="button"
          class="nav-item"
          class:active={currentPlace === place.id}
          aria-current={currentPlace === place.id ? 'page' : undefined}
          on:click={() => go(place)}
        >
          <svelte:component this={place.icon} size={17} />
          <span>{$t(place.labelKey)}</span>
          {#if place.id === 'apps' && appsBadge}<small>{appsBadge}</small>{/if}
        </button>
      {/each}
    </nav>
  {:else}
    <nav class="nav-scroll">
      {#each groups as group (group.titleKey)}
        <div class="nav-group">
          <h2>{$t(group.titleKey)}</h2>
          {#each group.items as item (item.id)}
            <button
              type="button"
              class="nav-item"
              class:active={current === item.id}
              aria-current={current === item.id ? 'page' : undefined}
              on:click={() => go(item)}
            >
              <svelte:component this={item.icon} size={17} />
              <span>{$t(item.labelKey)}</span>
              {#if item.countKey === 'hosts' && serverCount !== null}
                <small>{serverCount}</small>
              {:else if item.countKey === 'containers' && containerCount !== null}
                <small>{containerCount}</small>
              {:else if item.alertKey === 'backup' && backupAlert}
                <i class="alert-dot" aria-label={$t('sidebar.backupAlert')}></i>
              {/if}
            </button>
          {/each}
        </div>
      {/each}
    </nav>
  {/if}

  <div class="sidebar-footer">
    <button
      type="button"
      class="host-card"
      on:click={() => activeRoute.set(redesenho && $me.data?.role === 'admin' ? 'sistema-hosts' : 'operacao')}
      title={redesenho ? $t('nav.hosts') : $t('top.openOps')}
    >
      <span class="host-icon"><Server size={17} /></span>
      <span class="host-copy">
        {#if redesenho}<small class="you-are">{$t('rd.youAreIn')}</small>{/if}
        <strong>{hostName}</strong>
        {#if hostAddress}<small>{hostAddress}</small>{/if}
        <small class:online>
          <span class="vl-dot {online ? (groupedAlerts.length && !redesenho ? 'vl-dot-amber' : 'vl-dot-green') : 'vl-dot-red'}"></span>
          {online
            ? (groupedAlerts.length && !redesenho
              ? `${groupedAlerts.length} ${groupedAlerts.length === 1 ? $t('sidebar.alert') : $t('sidebar.alerts')}`
              : $t('sidebar.online'))
            : $t('sidebar.noResponse')}
        </small>
        {#if $system.data?.uptime_seconds}
          <small>Uptime {formatUptime($system.data.uptime_seconds)}</small>
        {/if}
        {#if $health.data?.version}<small>VerticeLab v{$health.data.version}</small>{/if}
      </span>
    </button>
    {#if redesenho}
      <div class="account-wrap">
        <button
          type="button"
          class="account-btn"
          aria-haspopup="menu"
          aria-expanded={accountOpen}
          aria-label={$t('top.accountMenu')}
          on:click={() => { accountOpen = !accountOpen; }}
        >
          <span class="account-avatar" aria-hidden="true">{initials}</span>
          <span class="account-copy">
            <strong>{$me.data?.username ?? '—'}</strong>
            <small>{$me.data?.role === 'admin' ? $t('role.admin') : $t('role.user')}</small>
          </span>
        </button>
        <div class="account-menu-anchor">
          <AccountMenu open={accountOpen} onClose={() => { accountOpen = false; }} />
        </div>
      </div>
    {/if}
  </div>
</aside>

<style>
  .sidebar {
    width: 208px;
    flex: none;
    min-height: 0;
    display: flex;
    flex-direction: column;
    border-right: 1px solid var(--vl-border);
    background: var(--vl-surface);
    backdrop-filter: blur(var(--vl-blur));
    -webkit-backdrop-filter: blur(var(--vl-blur));
    color: var(--vl-text);
  }
  /* Modo módulos: lateral um pouco mais larga e vidro sobre o papel de parede. */
  .sidebar.modulos { width: 224px; }
  /* Redesenho: lateral sólida (vidro só no Início e em overlay), marca e
     Ctrl+K visível no topo, conta no rodapé. */
  .sidebar.redesenho {
    width: 216px;
    background: var(--vl-surface-solid);
    backdrop-filter: none;
    -webkit-backdrop-filter: none;
  }
  .brand {
    display: flex; align-items: center; gap: 10px;
    padding: 16px 16px 12px; border: 0; background: none;
    color: inherit; font: inherit; text-align: left; cursor: pointer;
  }
  .brand-mark { color: var(--vl-accent); display: grid; place-items: center; }
  .brand-copy { display: grid; line-height: 1.15; }
  .brand-copy strong { font-size: 17px; font-weight: 750; letter-spacing: -.02em; }
  .brand-copy small { color: var(--vl-text-muted); font-size: 11px; }
  .search-btn {
    display: flex; align-items: center; gap: 9px;
    margin: 2px 10px 12px; padding: 10px 11px; min-height: 44px;
    border: 1px solid var(--vl-border-strong); border-radius: 8px;
    background: var(--vl-inset); color: var(--vl-text-muted);
    font: inherit; font-size: 12.5px; text-align: left; cursor: pointer;
  }
  .search-btn span { flex: 1; min-width: 0; }
  .search-btn kbd {
    padding: 2px 6px; border: 1px solid var(--vl-border); border-radius: 4px;
    background: var(--vl-surface-hover); color: var(--vl-text-muted); font-size: 10px;
  }
  .search-btn:hover { color: var(--vl-text); border-color: var(--vl-accent); }
  .nav-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 18px 10px 12px; }
  .nav-scroll.places { padding-top: 2px; }
  .nav-group + .nav-group { margin-top: 28px; }
  .nav-group h2 {
    margin: 0 10px 9px; color: var(--vl-text-dim); font-size: 11px;
    font-weight: 600; letter-spacing: .02em;
  }
  .nav-item {
    position: relative; width: 100%; min-height: 40px; display: flex; align-items: center; gap: 11px;
    padding: 8px 11px; border: 0; border-radius: 7px; background: transparent;
    color: var(--vl-text-muted); font: inherit; font-size: 13px; font-weight: 550;
    text-align: left; cursor: pointer;
  }
  .redesenho .nav-item { min-height: 44px; font-size: 14px; }
  .nav-item span { flex: 1; min-width: 0; }
  .nav-item small {
    min-width: 22px; padding: 2px 6px; border-radius: 999px;
    background: var(--vl-surface-hover); color: var(--vl-text-muted);
    font-size: 10px; font-weight: 700; text-align: center;
  }
  .nav-item:hover { background: var(--vl-surface-hover); color: var(--vl-text); }
  .nav-item.active { background: #1a222e; color: var(--vl-text); font-weight: 700; }
  .nav-item.active::before {
    content: ''; position: absolute; left: -10px; top: 7px; bottom: 7px; width: 3px;
    border-radius: 0 3px 3px 0; background: var(--vl-accent);
  }
  .nav-item.active :global(.lucide) { color: var(--vl-accent); }
  .alert-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--vl-red); }
  .sidebar-footer { padding: 12px 10px 14px; border-top: 1px solid var(--vl-border); display: grid; gap: 8px; }
  .host-card {
    width: 100%; display: flex; gap: 10px; padding: 11px;
    border: 1px solid var(--vl-border); border-radius: 8px;
    background: var(--vl-inset); color: inherit; font: inherit; text-align: left; cursor: pointer;
  }
  .host-card:hover { border-color: var(--vl-border-strong); background: var(--vl-surface-hover); }
  .host-icon {
    flex: none; width: 32px; height: 32px; display: grid; place-items: center;
    border: 1px solid var(--vl-border); border-radius: 7px; color: var(--vl-text-muted);
  }
  .host-copy { min-width: 0; display: grid; gap: 2px; }
  .host-copy strong { font-size: 12px; overflow-wrap: anywhere; }
  .host-copy small { display: flex; align-items: center; gap: 6px; color: var(--vl-text-muted); font-size: 10px; }
  .host-copy small.online { color: var(--vl-green); }
  .host-copy .you-are { text-transform: uppercase; letter-spacing: .06em; font-size: 9px; }
  .account-wrap { position: relative; }
  .account-btn {
    width: 100%; display: flex; align-items: center; gap: 10px;
    padding: 8px 10px; min-height: 48px;
    border: 0; border-radius: 8px; background: transparent;
    color: inherit; font: inherit; text-align: left; cursor: pointer;
  }
  .account-btn:hover { background: var(--vl-surface-hover); }
  .account-avatar {
    flex: none; width: 32px; height: 32px; display: grid; place-items: center;
    border-radius: 50%; background: #1b2430; color: var(--vl-text);
    font-size: 11px; font-weight: 750;
  }
  .account-copy { min-width: 0; display: grid; line-height: 1.2; }
  .account-copy strong { font-size: 13px; overflow-wrap: anywhere; }
  .account-copy small { color: var(--vl-text-muted); font-size: 11px; }
  .account-menu-anchor { position: absolute; left: 0; bottom: calc(100% + 8px); }
  .account-menu-anchor :global(.account-menu) { left: 0; bottom: 0; }
</style>
