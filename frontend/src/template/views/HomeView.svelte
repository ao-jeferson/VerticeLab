<script>
  import { Cpu, MemoryStick, ArrowLeftRight, Clock, RefreshCw, Plus, ExternalLink, MoreVertical, Thermometer, Globe, ArrowRight, Database, HardDrive } from 'lucide-svelte';
  import { system, containers, routes, backups } from '../../lib/live.js';
  import { prefs } from '../../lib/prefs.js';
  import { formatUptime, fullVolumes } from '../../lib/host.js';
  import { activeRoute, hostDetail, storeApp } from '../store.js';
  import Loading from '../../components/Loading.svelte';
  import AppSuggestions from '../../components/AppSuggestions.svelte';

  // Dados reais: /api/system, /api/containers e /api/routes. Nada de exemplo aqui.
  $: s = $system.data;
  $: memPercent = s && s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : 0;
  $: total = $containers.data ? ($containers.data.containers || []).length : null;
  $: running = $containers.data ? ($containers.data.containers || []).filter((c) => c.status === 'running').length : null;

  $: kpis = [
    { label: 'CPU', value: s ? `${s.cpu_percent_est ?? 0}%` : '—', sub: s ? `${s.cpu_model} · ${s.cpu_cores} núcleos` : 'Sem dados do host', pct: s?.cpu_percent_est ?? 0, icon: Cpu },
    { label: 'MEMÓRIA', value: s ? `${s.mem_used_gb} GB` : '—', sub: s ? `de ${s.mem_total_gb} GB · ${memPercent}% em uso` : 'Sem dados do host', pct: memPercent, icon: MemoryStick },
    { label: 'TEMPERATURA', value: s?.temp_c != null ? `${s.temp_c} °C` : '—', sub: !s ? 'Sem dados do host' : s.temp_c != null ? 'Processador · ver sensores' : 'Processador sem sensor · ver sensores', pct: s?.temp_c ?? 0, icon: Thermometer, detail: 'sensors' },
    { label: 'CONTAINERS', value: running !== null ? `${running}/${total}` : '—', sub: 'em execução', pct: total ? Math.round((100 * running) / total) : 0, icon: ArrowLeftRight },
    { label: 'UPTIME', value: formatUptime(s?.uptime_seconds), sub: s ? s.hostname : 'Sem dados do host', pct: 0, icon: Clock },
  ];

  $: apps = ($routes.data?.routes ?? []).filter((r) => !$prefs.hidden.includes(`s:${r.name}`)).map((r) => ({
    name: r.name,
    url: r.host,
    ok: r.ok,
    icon: Globe,
    color: '#0ea5e9',
  }));
</script>

<section class="page">
  <div class="page-header">
    <div>
      <h1>Início</h1>
      <p>Visão geral do host e das aplicações publicadas.</p>
    </div>
    <div class="header-actions">
      <button class="vl-btn" on:click={() => location.reload()}><RefreshCw size={14} /> Atualizar</button>
    </div>
  </div>

  <div class="kpi-grid">
    {#each kpis as kpi}
      <svelte:element
        this={kpi.detail ? 'button' : 'div'}
        type={kpi.detail ? 'button' : undefined}
        role={kpi.detail ? 'button' : undefined}
        class="kpi-card vl-glass"
        on:click={() => kpi.detail && hostDetail.set(kpi.detail)}
      >
        <div class="kpi-top">
          <svelte:component this={kpi.icon} size={18} />
          <span class="kpi-label">{kpi.label}</span>
        </div>
        <div class="kpi-value">{kpi.value}</div>
        <div class="kpi-sub">{kpi.sub}</div>
        <div class="kpi-bar">
          <div class="kpi-bar-fill" style="width: {kpi.pct}%"></div>
        </div>
      </svelte:element>
    {/each}
  </div>

  <div class="section-head">
    <h2>Aplicações</h2>
    <button class="link-muted link-btn" type="button" on:click={() => activeRoute.set('gitops')}>Ver todas <ArrowRight size={14} /></button>
  </div>

  {#if $prefs.widgets.length}
    <div class="apps-grid">
      {#each $prefs.widgets as w}
        {@const item = w.kind === 'container'
          ? ($containers.data?.containers ?? []).find((c) => c.name === w.target)
          : ($routes.data?.routes ?? []).find((r) => r.name === w.target)}
        <div class="app-card vl-glass">
          <div class="app-name">{w.title}</div>
          <div class="app-desc">{w.kind === 'container' ? 'Container' : 'Serviço'}</div>
          <div class="app-status">
            <span class="vl-dot {item && (item.status === 'running' || item.ok) ? 'vl-dot-green' : 'vl-dot-red'}"></span>
            <span>{!item ? 'Não encontrado' : w.kind === 'container' ? item.status : item.ok ? 'Online' : 'Indisponível'}</span>
          </div>
        </div>
      {/each}
    </div>
  {/if}

  <div class="apps-grid">
    {#each apps as app}
      <div class="app-card vl-glass">
        <div class="app-top">
          <div class="app-icon" style="background: {app.color}22; color: {app.color}">
            <svelte:component this={app.icon} size={20} />
          </div>
          <div class="app-status">
            <span class="vl-dot {app.ok ? 'vl-dot-green' : 'vl-dot-red'}"></span>
            <span>{app.ok ? 'Online' : 'Indisponível'}</span>
            <MoreVertical size={14} />
          </div>
        </div>
        <div class="app-name">{app.name}</div>
        <div class="app-url">
          <span>{app.url}</span>
          <ExternalLink size={13} />
        </div>
      </div>
    {:else}
      {#if $routes.loading}<Loading text="Carregando aplicações…" />{:else}<p class="muted">{$routes.error || $routes.data?.error ? `Traefik indisponível: ${$routes.data?.error ?? $routes.error}` : 'Nenhuma aplicação publicada pelo Traefik ainda.'}</p>{/if}
    {/each}
  </div>

  <AppSuggestions onPick={(app) => { storeApp.set(app); activeRoute.set('loja'); }} />

  <div class="bottom-grid">
    <div class="bottom-card vl-glass install-card">
      <div class="install-icon"><Plus size={22} /></div>
      <div class="install-title">Instalar app</div>
      <div class="install-sub">Procurar um app no catálogo</div>
      <button class="link-accent link-btn" type="button" on:click={() => activeRoute.set('loja')}>Abrir a Loja <ArrowRight size={14} /></button>
    </div>

    <div class="bottom-card vl-glass">
      <div class="card-head">
        <span class="card-title"><Database size={16} /> Backup</span>
        {#if $backups.data && $backups.data.backups.length}
          <span class="vl-badge vl-badge-green">Disponível</span>
        {:else}
          <span class="vl-badge">Sem backups</span>
        {/if}
      </div>
      {#if $backups.data && $backups.data.backups.length}
        {@const last = $backups.data.backups[0]}
        <div class="backup-main">{last.name}</div>
        <div class="backup-meta">{last.created} · {(last.size / 1024 / 1024).toFixed(1)} MB</div>
      {:else}
        <div class="backup-meta">Nenhum backup criado ainda.</div>
      {/if}
      <div class="card-foot">{$backups.data ? `${$backups.data.backups.length} backup(s) em ${$backups.data.dir}` : 'Sem dados de backup'}</div>
    </div>

    <button type="button" class="bottom-card vl-glass storage-card" on:click={() => hostDetail.set('storage')}>
      <span class="card-head">
        <span class="card-title"><HardDrive size={16} /> Armazenamento</span>
        <span class="card-meta">ver detalhes</span>
      </span>
      {#each s?.disks ?? [] as d}
        <span class="disk">
          <span class="disk-line"><span class="disk-name">{d.model || d.type} · {d.device}</span> <b>{d.percent != null ? `${d.percent}%` : '—'}</b></span>
          <span class="kpi-bar"><span class="kpi-bar-fill" class:full={fullVolumes([d], 85).length} style="width: {d.percent ?? 0}%"></span></span>
          <span class="disk-sub">{d.percent != null ? `${d.used_gb} de ${d.total_gb} GB` : s.disks_loading ? 'Lendo a ocupação…' : d.volumes.length ? 'Ocupação indisponível' : `${d.size_gb} GB, sem volume montado`}</span>
        </span>
      {:else}
        <span class="disk-sub">{$system.loading ? 'Lendo os discos…' : 'Nenhum disco encontrado.'}</span>
      {/each}
    </button>
  </div>
</section>

<style>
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
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 14px;
  }

  .kpi-card {
    padding: 16px;
    border-radius: 14px;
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
    font-size: 11.5px;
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

  .link-btn { background: none; border: 0; padding: 0; font: inherit; cursor: pointer; }
  .link-muted {
    color: var(--vl-text-muted);
  }

  .link-accent {
    color: var(--vl-accent-text);
    font-weight: 500;
  }

  .apps-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
  }

  .app-card {
    padding: 16px;
    border-radius: 14px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .app-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .app-icon {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .app-status {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--vl-green);
  }

  .app-name {
    font-size: 15px;
    font-weight: 600;
  }

  .app-desc {
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .app-url {
    margin-top: 4px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 7px 10px;
    border-radius: 8px;
    background: rgba(0, 0, 0, 0.14);
    border: 1px solid var(--vl-border);
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .bottom-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
  }

  .bottom-card {
    padding: 16px;
    border-radius: 14px;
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
    font-size: 12.5px;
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
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .restore-pill {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px;
    border-radius: 10px;
    background: var(--vl-green-soft);
    color: var(--vl-green);
  }

  .restore-title {
    font-size: 13px;
    font-weight: 600;
  }

  .restore-sub {
    font-size: 11.5px;
    opacity: 0.85;
  }

  .card-foot {
    font-size: 12px;
    color: var(--vl-text-dim);
    margin-top: auto;
  }

  .storage-body {
    display: flex;
    align-items: center;
    gap: 16px;
  }

  .donut {
    width: 82px;
    height: 82px;
    border-radius: 50%;
    background: conic-gradient(var(--vl-accent) 0% 68%, var(--vl-border) 68% 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .donut-inner {
    width: 60px;
    height: 60px;
    border-radius: 50%;
    background: var(--vl-surface-solid);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    font-size: 11px;
  }

  .storage-list {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 12px;
  }

  .storage-list div {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .storage-list b {
    margin-left: auto;
  }

  .dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
  }
  .dot.red { background: var(--vl-accent); }
  .dot.blue { background: var(--vl-blue); }
  .dot.gray { background: var(--vl-text-muted); }
  .dot.muted { background: var(--vl-text-dim); }

  @media (max-width: 1100px) {
    .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .apps-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .bottom-grid { grid-template-columns: 1fr; }
  }
</style>
