<script>
  import BrandMark from '../../components/BrandMark.svelte';
  import { Server, ChevronRight } from 'lucide-svelte';
  import { navFor } from '../nav.js';
  import { activeRoute, settingsSection } from '../store.js';
  import { system, containers, me, health, alerts } from '../../lib/live.js';
  import { countStacks } from '../../lib/stacks.js';
  import { t } from '../../lib/i18n.js';

  // Contagem real de containers, com o VerticeLab como um só, e rótulo de versão do backend.
  $: containerCount = $containers.data?.containers ? countStacks($containers.data.containers) : null;
  $: alertCount = $alerts.data?.alerts?.length ?? 0;
  $: memPercent = $system.data && $system.data.mem_total_gb
    ? Math.round((100 * $system.data.mem_used_gb) / $system.data.mem_total_gb)
    : 0;
</script>

<aside class="sidebar vl-glass">
  <button class="brand" type="button" aria-label={$t('nav.goHome')} on:click={() => activeRoute.set('inicio')}>
    <div class="brand-logo"><BrandMark size={24} /></div>
    <div>
      <div class="brand-title">VerticeLab</div>
      <div class="brand-sub">HOMELAB · SELF-HOSTED</div>
    </div>
  </button>

  <nav class="nav-list">
    {#each navFor($me.data?.role) as item (item.id)}
      <button
        class="nav-item"
        class:active={$activeRoute === item.id}
        on:click={() => activeRoute.set(item.id)}
      >
        <svelte:component this={item.icon} size={18} />
        <span class="nav-label">{$t(item.labelKey)}</span>
        {#if item.countKey === 'containers' && containerCount !== null}
          <span class="nav-badge">{containerCount}</span>
        {/if}
      </button>
    {/each}
  </nav>

  <div class="sidebar-footer">
    <div class="host-card">
      <div class="host-row">
        <Server size={16} />
        <span class="host-name">{$system.data?.hostname || 'Host'}</span>
      </div>
      <div class="host-meta">{$system.data?.cpu_model ?? $t('host.noData')}</div>
      <div class="host-status" class:warn={!$system.error && alertCount}>
        <span class="vl-dot {$system.error ? 'vl-dot-red' : alertCount ? 'vl-dot-amber' : 'vl-dot-green'}"></span>
        <span>{$system.error ? $t('host.metricsUnavailable') : alertCount ? `${$t('host.responding')} · ${alertCount === 1 ? '1 alerta' : `${alertCount} alertas`}` : $t('host.responding')}</span>
      </div>
      <div class="host-bar">
        <div class="host-bar-fill" style="width: {memPercent}%"></div>
      </div>
    </div>

    {#if $health.data?.version}
      <div class="version-row">
        <span>VerticeLab v{$health.data.version}</span>
      </div>
    {/if}

    <button class="user-card" type="button" aria-label={$t('sidebar.openSession')} on:click={() => { settingsSection.set('geral'); activeRoute.set('configuracoes'); }}>
      <div class="avatar">{($me.data?.username ?? '?').slice(0, 2).toUpperCase()}</div>
      <div class="user-info">
        <div class="user-name">{$me.data?.username ?? '—'}</div>
        <div class="user-role">{$me.data?.role === 'admin' ? $t('role.admin') : $t('role.user')}</div>
      </div>
      <ChevronRight size={16} />
    </button>
  </div>
</aside>

<style>
  .sidebar {
    width: 240px;
    flex-shrink: 0;
    display: flex;
    flex-direction: column;
    padding: 16px 12px;
    border-radius: 16px;
    height: calc(100vh - 24px);
    position: sticky;
    top: 12px;
  }

  .brand {
    border: 0;
    background: none;
    color: inherit;
    text-align: left;
    cursor: pointer;
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 4px 8px 18px;
  }

  .brand-logo {
    width: 34px;
    height: 34px;
    border-radius: 10px;
    background: var(--vl-accent);
    color: var(--vl-on-accent);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .brand-title {
    font-weight: 700;
    font-size: 16px;
    letter-spacing: -0.02em;
  }

  .brand-sub {
    font-size: 10px;
    color: var(--vl-text-dim);
    letter-spacing: 0.06em;
  }

  .nav-list {
    display: flex;
    flex-direction: column;
    gap: 4px;
    flex: 1;
  }

  .nav-item {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 9px 12px;
    border-radius: 10px;
    border: none;
    background: transparent;
    color: var(--vl-text-muted);
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
    text-align: left;
    transition: all 0.15s ease;
  }

  .nav-item:hover {
    background: var(--vl-surface-hover);
    color: var(--vl-text);
  }

  .nav-item.active {
    background: var(--vl-accent-soft);
    color: var(--vl-accent-text);
    font-weight: 600;
  }

  .nav-label {
    flex: 1;
  }

  .nav-badge {
    font-size: 11px;
    padding: 1px 7px;
    border-radius: 999px;
    background: var(--vl-border);
    color: var(--vl-text);
  }

  .sidebar-footer {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding-top: 12px;
    border-top: 1px solid var(--vl-border);
  }

  .host-card {
    padding: 10px;
    border-radius: 10px;
    background: var(--vl-inset);
    border: 1px solid var(--vl-border);
  }

  .host-row {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 13px;
    font-weight: 600;
  }

  .host-meta {
    font-size: 11px;
    color: var(--vl-text-dim);
    margin: 2px 0 6px;
  }

  .host-status.warn { color: var(--vl-amber); }
  .host-status {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    color: var(--vl-green);
    margin-bottom: 6px;
  }

  .host-bar {
    height: 3px;
    border-radius: 99px;
    background: var(--vl-border);
    overflow: hidden;
  }

  .host-bar-fill {
    width: 68%;
    height: 100%;
    background: var(--vl-accent);
  }

  .version-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11px;
    color: var(--vl-text-dim);
    padding: 0 4px;
  }

  .user-card {
    width: 100%;
    border: 1px solid var(--vl-border);
    color: var(--vl-text);
    text-align: left;
    cursor: pointer;
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 6px 8px;
    border-radius: 10px;
    background: var(--vl-surface-hover);
  }

  .avatar {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    background: var(--vl-accent);
    color: var(--vl-on-accent);
    font-size: 12px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .user-card:hover {
    border-color: var(--vl-border-strong);
  }

  .user-info {
    flex: 1;
    min-width: 0;
  }

  .user-name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 13px;
    font-weight: 600;
  }

  .user-role {
    font-size: 11px;
    color: var(--vl-text-dim);
  }
</style>
