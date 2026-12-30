<script>
  import { t } from '../../lib/i18n.js';
  import {
    Search,
    Sun,
    Moon,
    Smartphone,
    Plus,
    Cpu,
    MemoryStick,
    Thermometer,
    HardDrive,
    Clock,
  } from 'lucide-svelte';
  import { themeState, activeRoute, hostDetail, searchOpen } from '../store.js';
  import { isAdmin, system } from '../../lib/live.js';
  import { formatUptime } from '../../lib/host.js';
  import { notifications } from '../../lib/notifications.js';

  // Alertas abertos: o selo "saudável" some e o aviso vai para Operação, o único lugar de alertas.
  const isMac = /Mac|iPhone|iPad/.test(navigator.platform);

  $: s = $system.data;
  $: alertOpen = $notifications.filter((n) => n.level === 'alerta').length;
  $: memPercent = s && s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : null;

  function toggleMode() {
    themeState.update((s) => ({
      ...s,
      mode: s.mode === 'dark' ? 'light' : 'dark',
    }));
  }

  function toggleMobilePreview() {
    themeState.update((s) => ({
      ...s,
      mobilePreview: !s.mobilePreview,
    }));
  }
</script>

<header class="topbar vl-raised">
  <button type="button" class="search-box" aria-keyshortcuts="Control+K Meta+K" on:click={() => searchOpen.set(true)}>
    <Search size={15} />
    <span>{$t('top.search')}</span>
    <kbd>{isMac ? '⌘K' : 'Ctrl K'}</kbd>
  </button>

  <div class="topbar-right">
    <div class="status-pill" class:warn={alertOpen && !$system.error} class:down={$system.error}>
      <span class="vl-dot {$system.error ? 'vl-dot-red' : alertOpen ? 'vl-dot-amber' : 'vl-dot-green'}"></span>
      <span>{s ? `${s.hostname || 'Host'}${$system.error || alertOpen ? '' : ' ' + $t('host.healthy')}` : $t('host.noData')}</span>
      {#if alertOpen}<button type="button" class="alert-link" on:click={() => activeRoute.set('operacao')}>{alertOpen === 1 ? '1 alerta' : `${alertOpen} alertas`}</button>{/if}
    </div>

    <div class="quick-metrics">
      <span><Cpu size={13} /> {s ? `${s.cpu_percent_est ?? 0}%` : '—'}</span>
      <span><MemoryStick size={13} /> {memPercent !== null ? `${memPercent}%` : '—'}</span>
      <button type="button" title={s && s.temp_c == null ? $t('top.noTempSensor') : $t('top.seeSensors')} on:click={() => hostDetail.set('sensors')}>
        <Thermometer size={13} /> {s && s.temp_c != null ? `${s.temp_c}°C` : '—'}
      </button>
      <button type="button" title={$t('top.seeDisks')} on:click={() => hostDetail.set('storage')}>
        <HardDrive size={13} /> {s?.disks?.[0]?.percent != null ? `${s.disks[0].percent}%` : '—'}
      </button>
      <span><Clock size={13} /> {formatUptime(s?.uptime_seconds)}</span>
    </div>

    <button class="vl-icon-btn" on:click={toggleMode} title="Trocar entre tema claro e escuro" aria-label="Trocar entre tema claro e escuro">
      {#if $themeState.mode === 'dark'}
        <Sun size={16} />
      {:else}
        <Moon size={16} />
      {/if}
    </button>

    <button
      class="vl-icon-btn"
      on:click={toggleMobilePreview}
      title={$t('top.phonePreview')}
      aria-label={$t('top.phonePreview')}
    >
      <Smartphone size={16} />
    </button>

    {#if $isAdmin}<button class="vl-btn vl-btn-primary" on:click={() => activeRoute.set('loja')} title="Instalar um app da Loja">
      <Plus size={15} />
      <span>{$t('top.installApp')}</span>
    </button>{/if}
  </div>
</header>

<style>
  .topbar {
    position: sticky;
    top: 12px;
    z-index: 15;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 10px 16px;
    border-radius: 14px;
    margin-bottom: 16px;
  }

  .search-box {
    font: inherit;
    font-size: 13px;
    cursor: pointer;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 7px 12px;
    border-radius: 10px;
    background: var(--vl-inset);
    border: 1px solid var(--vl-border);
    flex: 0 1 360px;
    min-width: 0;
    color: var(--vl-text-muted);
  }

  .search-box span { flex: 1; min-width: 0; text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .search-box:hover { border-color: var(--vl-border-strong); color: var(--vl-text); }

  .search-box kbd {
    font-size: 11px;
    padding: 2px 6px;
    border-radius: 5px;
    background: var(--vl-border);
    color: var(--vl-text-muted);
  }

  .topbar-right {
    flex: none;
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .status-pill {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 5px 10px;
    border-radius: 999px;
    background: var(--vl-green-soft);
    color: var(--vl-green);
    font-size: 12px;
    font-weight: 500;
  }

  .quick-metrics {
    display: flex;
    align-items: center;
    gap: 12px;
    font-size: 12px;
    color: var(--vl-text-muted);
    padding: 0 8px;
    border-left: 1px solid var(--vl-border);
    border-right: 1px solid var(--vl-border);
  }

  .quick-metrics span,
  .quick-metrics button {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }

  .quick-metrics button {
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }

  .quick-metrics button:hover {
    color: var(--vl-text);
    text-decoration: underline;
  }

  .status-pill.warn { background: var(--vl-amber-soft); color: var(--vl-amber); }
  .status-pill.down { background: var(--vl-red-soft, var(--vl-amber-soft)); color: var(--vl-red); }
  .alert-link { border: 0; background: none; color: var(--vl-red); font: inherit; font-size: 12px; font-weight: 600; cursor: pointer; padding: 0; }
  .bell-count {
    position: absolute;
    top: 0;
    right: 0;
    min-width: 16px;
    height: 16px;
    padding: 0 4px;
    box-sizing: border-box;
    border-radius: 999px;
    background: var(--vl-accent);
    color: var(--vl-on-accent);
    font-size: 10px;
    font-weight: 700;
    line-height: 16px;
    text-align: center;
  }

  @media (max-width: 1400px) {
    .quick-metrics {
      display: none;
    }
  }
</style>
