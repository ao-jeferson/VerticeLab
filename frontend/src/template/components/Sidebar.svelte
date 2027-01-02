<script>
  import { Server } from 'lucide-svelte';
  import { sidebarFor, moduleSidebarFor, activeNavId } from '../nav.js';
  import { moduleForRoute } from '../../lib/shell-layout.js';
  import { activeRoute, hostDetail, settingsSection, themeState } from '../store.js';
  import { alerts, containers, health, me, network, system } from '../../lib/live.js';
  import { api } from '../../lib/api.js';
  import { groupAlerts } from '../../lib/alerts.js';
  import { formatUptime } from '../../lib/host.js';
  import { t } from '../../lib/i18n.js';

  let serverCount = null;
  let serverRequested = false;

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

  $: containerCount = $containers.data?.containers?.length ?? null;
  $: groupedAlerts = groupAlerts($alerts.data?.alerts ?? []);
  $: backupAlert = groupedAlerts.some((a) => a.kind === 'backup');
  $: current = activeNavId($activeRoute, $settingsSection);
  // Layout opcional: a lateral mostra as opções do módulo aberto no topo.
  $: groups = $themeState.shell === 'modulos'
    ? moduleSidebarFor(moduleForRoute($activeRoute, $settingsSection), $me.data?.role)
    : sidebarFor($me.data?.role);
  $: hostName = $system.data?.hostname || 'Host';
  $: hostAddress = $network.data?.lan_ip || $network.data?.tailscale_ip || '';
  $: online = !!$system.data && !$system.error;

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

<aside class="sidebar" class:modulos={$themeState.shell === 'modulos'} aria-label={$t('sidebar.aria')}>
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

  <div class="sidebar-footer">
    <button type="button" class="host-card" on:click={() => activeRoute.set('operacao')} title={$t('top.openOps')}>
      <span class="host-icon"><Server size={17} /></span>
      <span class="host-copy">
        <strong>{hostName}</strong>
        {#if hostAddress}<small>{hostAddress}</small>{/if}
        <small class:online>
          <span class="vl-dot {online ? (groupedAlerts.length ? 'vl-dot-amber' : 'vl-dot-green') : 'vl-dot-red'}"></span>
          {online ? (groupedAlerts.length ? `${groupedAlerts.length} ${groupedAlerts.length === 1 ? $t('sidebar.alert') : $t('sidebar.alerts')}` : $t('sidebar.online')) : $t('sidebar.noResponse')}
        </small>
        {#if $system.data?.uptime_seconds}
          <small>Uptime {formatUptime($system.data.uptime_seconds)}</small>
        {/if}
        {#if $health.data?.version}<small>VerticeLab v{$health.data.version}</small>{/if}
      </span>
    </button>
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
  .nav-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 18px 10px 12px; }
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
  .sidebar-footer { padding: 12px 10px 14px; border-top: 1px solid var(--vl-border); }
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
</style>
