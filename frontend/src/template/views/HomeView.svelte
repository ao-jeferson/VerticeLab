<script>
  import { t, locale } from '../../lib/i18n.js';
  import { Cpu, MemoryStick, Container, Clock, RefreshCw, Plus, Thermometer, ArrowRight, DatabaseBackup, HardDrive } from 'lucide-svelte';
  import { system, containers, routes, appBackups, installedApps, isAdmin } from '../../lib/live.js';
  import { prefs } from '../../lib/prefs.js';
  import { homeApps, isHidden } from '../../lib/apps.js';
  import { formatUptime, fullVolumes } from '../../lib/host.js';
  import { backupSummary } from '../../lib/backup.js';
  import { activeRoute, hostDetail, settingsSection, storeApp } from '../store.js';
  import Loading from '../../components/Loading.svelte';
  import HomeCanvas from '../../components/HomeCanvas.svelte';
  import AppSuggestions from '../../components/AppSuggestions.svelte';

  // Dados reais: /api/system, /api/containers e /api/routes. Nada de exemplo aqui.
  $: s = $system.data;
  $: memPercent = s && s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : 0;
  $: total = $containers.data ? ($containers.data.containers || []).length : null;
  $: running = $containers.data ? ($containers.data.containers || []).filter((c) => c.status === 'running').length : null;

  const num = (v) => Number(v ?? 0).toLocaleString($locale);
  $: kpis = [
    { label: 'CPU', value: s ? `${num(s.cpu_percent_est ?? 0)}%` : '—', sub: s ? `${s.cpu_model ?? $t('home.cpu')} · ${$t('hm.cores').replace('{count}', s.cpu_cores != null ? num(s.cpu_cores) : '—')}` : $t('host.noData'), pct: s ? (s.cpu_percent_est ?? 0) : null, icon: Cpu, detail: 'cpu' },
    { label: $t('home.memory'), value: s ? `${num(s.mem_used_gb)} GB` : '—', sub: s ? $t('hm.memoryOf').replace('{total}', num(s.mem_total_gb)).replace('{percent}', num(memPercent)) : $t('host.noData'), pct: memPercent, icon: MemoryStick, detail: 'memory' },
    { label: $t('home.temperature'), value: s?.temp_c != null ? `${num(s.temp_c)} °C` : '—', sub: !s ? $t('host.noData') : s.temp_c != null ? $t('home.cpuSeeSensors') : $t('home.cpuNoSensor'), pct: s?.temp_c != null ? Math.min(100, s.temp_c) : null, icon: Thermometer, detail: 'sensors' },
    { label: $t('home.containers'), value: running !== null ? `${num(running)}/${num(total)}` : '—', sub: $t('hm.running'), pct: total ? Math.round((100 * running) / total) : null, icon: Container, detail: 'containers' },
    { label: $t('home.uptime'), value: formatUptime(s?.uptime_seconds), sub: s ? s.hostname : $t('host.noData'), pct: null, icon: Clock, detail: 'uptime' },
  ];

  $: backup = $appBackups.data ? backupSummary($appBackups.data.apps, $t, $locale) : null;
  $: apps = homeApps($installedApps.data ?? [], $prefs.hidden);
  $: hiddenApps = ($installedApps.data ?? []).filter((a) => isHidden(a, $prefs.hidden));
</script>

<section class="page">
  <div class="page-header">
    <div>
      <h1>{$t('home.canvas')}</h1>
      <p class="home-date">{new Date().toLocaleDateString($locale, { weekday: 'long', day: 'numeric', month: 'long' })}</p>
      <p>{$t('hm.subtitle')}</p>
    </div>
    <div class="header-actions">
      <button class="vl-btn" on:click={() => location.reload()}><RefreshCw size={14} /> {$t('common.refresh')}</button>
    </div>
  </div>

  <!-- Faixa de status de uma linha: a grade de apps é o protagonista logo abaixo. -->
  <div class="status-strip vl-glass" aria-label={$t('hm.serverState')}>
    {#each kpis as kpi}
      <button
        type="button"
        class="status-item"
        title={$t('hm.seeDetailsTitle')}
        on:click={() => hostDetail.set(kpi.detail)}
      >
        <svelte:component this={kpi.icon} size={14} />
        <span class="status-label">{kpi.label}</span>
        <strong>{kpi.value}</strong>
      </button>
    {/each}
  </div>

  <!-- [C23] Grade customizável: apps, widgets e pastas numa grade só.
       A Visão Geral continua sendo a tela padrão; Apps e Loja seguem no menu. -->
  {#if $installedApps.loading && !apps.length}
    <Loading text={$t('home.loadingApps')} />
  {:else}
    <HomeCanvas {apps} {hiddenApps} />
    {#if !apps.length && $installedApps.error}<p class="muted">{$t('hm.dockerUnavailable').replace('{error}', $installedApps.error)}</p>{/if}
  {/if}

  {#if $isAdmin}<AppSuggestions onPick={(app) => { storeApp.set(app); activeRoute.set('loja'); }} />{/if}

  <div class="bottom-grid">
    {#if $isAdmin}<div class="bottom-card vl-glass install-card">
      <div class="install-icon"><Plus size={22} /></div>
      <div class="install-title">{$t('top.installApp')}</div>
      <div class="install-sub">{$t('home.searchCatalog')}</div>
      <button class="link-accent link-btn" type="button" on:click={() => activeRoute.set('loja')}>{$t('home.openStore')} <ArrowRight size={14} /></button>
    </div>{/if}

    <div class="bottom-card vl-glass">
      <div class="card-head">
        <span class="card-title"><DatabaseBackup size={16} /> {$t('home.backup')}</span>
        {#if backup}<span class="vl-badge vl-badge-{backup.tone}">{backup.badge}</span>{/if}
      </div>
      {#if backup}
        <div class="backup-main">{backup.title}</div>
        <div class="backup-meta">{backup.text}</div>
      {:else}
        <div class="backup-meta">{$appBackups.loading ? $t('home.readingBackups') : $t('home.backupsUnavailable')}</div>
      {/if}
      {#if backup}<button class="link-accent link-btn" type="button" on:click={() => { settingsSection.set('backup'); activeRoute.set('configuracoes'); }}>{$t('home.seeBackups')} <ArrowRight size={14} /></button>{/if}
    </div>

    <button type="button" class="bottom-card vl-glass storage-card" on:click={() => hostDetail.set('storage')}>
      <span class="card-head">
        <span class="card-title"><HardDrive size={16} /> {$t('home.storage')}</span>
        <span class="card-meta">{$t('home.seeDetails')}</span>
      </span>
      {#each s?.disks ?? [] as d}
        <span class="disk">
          <span class="disk-line"><span class="disk-name">{d.model || d.type} · {d.device}</span> <b>{d.percent != null ? `${num(d.percent)}%` : '—'}</b></span>
          <span class="kpi-bar"><span class="kpi-bar-fill" class:full={fullVolumes([d], 85).length} style="width: {d.percent ?? 0}%"></span></span>
          <span class="disk-sub">{d.percent != null ? $t('hm.diskUsed').replace('{used}', num(d.used_gb)).replace('{total}', num(d.total_gb)) : s.disks_loading ? $t('home.readingUsage') : d.volumes.length ? $t('home.usageUnavailable') : $t('hm.diskNoVolume').replace('{size}', num(d.size_gb))}</span>
        </span>
      {:else}
        <span class="disk-sub">{#if $system.loading}<Loading inline text={$t('home.readingDisks')} />{:else}{$t('hm.noDisk')}{/if}</span>
      {/each}
    </button>
  </div>
</section>

<style>
  .home-date { margin: 2px 0 0; font-size: 14px; color: var(--vl-text-muted); }
  .status-strip { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; padding: 10px 16px; border-radius: 10px; }
  .status-item { display: inline-flex; align-items: center; gap: 6px; min-width: 0; padding: 0; border: 0; background: none; color: inherit; font: inherit; font-size: 13px; }
  button.status-item { cursor: pointer; }
  button.status-item:hover strong { color: var(--vl-accent-text); }
  .status-label { color: var(--vl-text-muted); }
  .status-item strong { font-variant-numeric: tabular-nums; }
  .storage-card { color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .storage-card:hover { border-color: var(--vl-border-strong); }
  .disk { display: flex; flex-direction: column; gap: 4px; }
  .disk-line { display: flex; gap: 8px; font-size: 13px; }
  .disk-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .disk-sub { font-size: 12px; color: var(--vl-text-muted); }
  .kpi-bar-fill { display: block; }
  .kpi-bar-fill.full { background: var(--vl-red); }

  .page {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }

  .page-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .page-header h1 {
    margin: 0;
    font-size: 24px;
    font-weight: 700;
  }

  .page-header p {
    margin: 4px 0 0;
    font-size: 13px;
    color: var(--vl-text-muted);
  }

  .header-actions {
    display: flex;
    gap: 8px;
  }

  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr));
    gap: 14px;
  }

  .kpi-card {
    padding: 16px;
    border-radius: 10px;
    min-width: 0;
    display: flex;
    flex-direction: column;
    color: inherit;
    font: inherit;
    text-align: left;
  }

  button.kpi-card {
    cursor: pointer;
  }

  button.kpi-card:hover {
    border-color: var(--vl-border-strong);
  }

  .kpi-top {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--vl-text-muted);
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.04em;
  }

  .kpi-value {
    font-size: 24px;
    font-weight: 700;
    margin: 8px 0 2px;
    font-variant-numeric: tabular-nums;
  }

  .kpi-sub {
    font-size: 12px;
    color: var(--vl-text-dim);
    margin-bottom: 10px;
  }

  .kpi-bar {
    height: 4px;
    border-radius: 99px;
    flex: none;
    background: var(--vl-border);
    overflow: hidden;
  }

  .kpi-bar-fill {
    height: 100%;
    background: var(--vl-accent);
  }

  /* Sem medida para mostrar: a trilha some, mas o cartão mantém a altura das irmãs. */
  .kpi-bar-idle {
    visibility: hidden;
  }

  .section-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .section-head h2 {
    margin: 0;
    font-size: 16px;
    font-weight: 600;
  }

  .link-muted,
  .link-accent {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 13px;
    cursor: pointer;
  }

  .link-btn { background: none; border: 0; padding: 0; cursor: pointer; }
  .link-muted {
    color: var(--vl-text-muted);
  }

  .link-accent {
    color: var(--vl-accent-text);
    font-weight: 500;
  }

  .bottom-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr));
    gap: 14px;
  }

  .bottom-card {
    padding: 16px;
    border-radius: 10px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .install-card {
    align-items: center;
    justify-content: center;
    text-align: center;
    border-style: dashed;
  }

  .install-icon {
    width: 44px;
    height: 44px;
    border-radius: 50%;
    border: 1px solid var(--vl-accent);
    color: var(--vl-accent-text);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .install-title {
    font-weight: 600;
    font-size: 15px;
  }

  .install-sub {
    font-size: 13px;
    color: var(--vl-text-muted);
  }

  .card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .card-title {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-weight: 600;
    font-size: 14px;
  }

  .card-meta {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .backup-main {
    font-size: 18px;
    font-weight: 700;
  }

  .backup-meta {
    font-size: 13px;
    color: var(--vl-text-muted);
  }
@media (max-width: 768px) {
    .page { min-width: 0; max-width: 100%; overflow: hidden; } .page > * { min-width: 0; max-width: 100%; } :global(.mobile-shell .boards), :global(.mobile-shell .head) { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; } :global(.mobile-shell .board-chip), :global(.mobile-shell .chip) { flex: none; }
    .page-header { align-items: flex-start; }
    .status-strip { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; }
    .status-item { flex: none; }
    :global(.mobile-shell .canvas) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    :global(.mobile-shell .canvas-item.wide) { grid-column: span 2; }
    .bottom-grid { grid-template-columns: minmax(0, 1fr); }
  }
</style>
