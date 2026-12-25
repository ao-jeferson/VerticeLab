<script>
  import {
    Search,
    Bell,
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
  import { themeState, activeRoute, hostDetail } from '../store.js';
  import { system } from '../../lib/live.js';
  import { formatUptime } from '../../lib/host.js';
  import { notifications } from '../../lib/notifications.js';
  import NotificationsPanel from './NotificationsPanel.svelte';
  let notifOpen = false;

  $: s = $system.data;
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

<header class="topbar vl-glass">
  <div class="search-box">
    <Search size={15} />
    <input type="text" placeholder="Pesquisar apps, arquivos, commits..." />
    <kbd>⌘K</kbd>
  </div>

  <div class="topbar-right">
    <div class="status-pill">
      <span class="vl-dot {$system.error ? 'vl-dot-red' : 'vl-dot-green'}"></span>
      <span>{s ? `${s.hostname || 'Host'} ${$system.error ? '' : 'saudável'}` : 'Sem dados do host'}</span>
    </div>

    <div class="quick-metrics">
      <span><Cpu size={13} /> {s ? `${s.cpu_percent_est ?? 0}%` : '—'}</span>
      <span><MemoryStick size={13} /> {memPercent !== null ? `${memPercent}%` : '—'}</span>
      <button type="button" title={s && s.temp_c == null ? 'Processador sem sensor de temperatura. Ver todos os sensores' : 'Ver todos os sensores'} on:click={() => hostDetail.set('sensors')}>
        <Thermometer size={13} /> {s && s.temp_c != null ? `${s.temp_c}°C` : '—'}
      </button>
      <button type="button" title="Ver todos os discos" on:click={() => hostDetail.set('storage')}>
        <HardDrive size={13} /> {s?.disks?.[0]?.percent != null ? `${s.disks[0].percent}%` : '—'}
      </button>
      <span><Clock size={13} /> {formatUptime(s?.uptime_seconds)}</span>
    </div>

    <button class="icon-btn" on:click={toggleMode} title="Alternar tema Claro/Escuro">
      {#if $themeState.mode === 'dark'}
        <Sun size={16} />
      {:else}
        <Moon size={16} />
      {/if}
    </button>

    <button
      class="icon-btn"
      on:click={toggleMobilePreview}
      title="Pré-visualizar versão Mobile"
    >
      <Smartphone size={16} />
    </button>

    <button class="icon-btn bell-btn" title="Notificações" aria-label="Notificações" on:click={() => (notifOpen = !notifOpen)}>
      <Bell size={16} />
      {#if $notifications.length}<span class="bell-dot"></span>{/if}
    </button>
    <NotificationsPanel open={notifOpen} onClose={() => (notifOpen = false)} />

    <button class="vl-btn vl-btn-primary" on:click={() => activeRoute.set('configuracoes')}>
      <Plus size={15} />
      <span>Adicionar</span>
    </button>
  </div>
</header>

<style>
  .topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 10px 16px;
    border-radius: 14px;
    margin-bottom: 16px;
  }

  .search-box {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 7px 12px;
    border-radius: 10px;
    background: rgba(0, 0, 0, 0.14);
    border: 1px solid var(--vl-border);
    min-width: 280px;
    color: var(--vl-text-muted);
  }

  .search-box input {
    background: transparent;
    border: none;
    outline: none;
    color: var(--vl-text);
    font-size: 13px;
    flex: 1;
  }

  .search-box kbd {
    font-size: 11px;
    padding: 2px 6px;
    border-radius: 5px;
    background: var(--vl-border);
    color: var(--vl-text-muted);
  }

  .topbar-right {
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

  .icon-btn {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    border: 1px solid var(--vl-border);
    background: var(--vl-surface);
    color: var(--vl-text);
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    position: relative;
  }

  .icon-btn:hover {
    background: var(--vl-surface-hover);
  }

  .bell-dot {
    position: absolute;
    top: 7px;
    right: 8px;
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--vl-accent);
  }

  @media (max-width: 1100px) {
    .quick-metrics {
      display: none;
    }
  }
</style>
