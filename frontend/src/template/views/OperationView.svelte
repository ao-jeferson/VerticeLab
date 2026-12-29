<script>
  import { AlertTriangle, Server, Thermometer, Container, Rocket } from 'lucide-svelte';
  import { alerts as alertStore, system, containers, history, installedApps } from '../../lib/live.js';
  import { formatUptime } from '../../lib/host.js';
  import { hostDetail, openAppPanel } from '../store.js';
  import { appOfContainer, statusLabel } from '../../lib/apps.js';
  import { splitPlatform } from '../../lib/stacks.js';
  import { formatWhen } from '../../lib/versions.js';
  import PlatformStack from '../../components/PlatformStack.svelte';
  import ContainerShortcuts from '../../components/ContainerShortcuts.svelte';
  import Loading from '../../components/Loading.svelte';

  // Tudo vem de APIs reais: /api/system, /api/containers, /api/alerts e /api/history.
  $: s = $system.data;
  $: memPercent = s && s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : 0;
  $: diskPercent = s?.disks?.[0]?.percent ?? 0;
  $: list = $containers.data?.containers ?? [];
  $: platform = splitPlatform(list);
  $: stopped = list.filter((c) => c.status !== 'running');
  $: alerts = $alertStore.data?.alerts ?? [];
  function openContainer(name) {
    const app = appOfContainer($installedApps.data ?? [], name);
    if (app) openAppPanel(app);
  }
  $: deploys = $history.data?.history ?? [];
</script>

<section class="page">
  {#if alerts.length}
    <div class="alert-bar vl-glass">
      <div class="alert-left">
        <AlertTriangle size={18} color="var(--vl-red)" />
        <div>
          <strong>{alerts.length === 1 ? '1 alerta ativo exige ação' : `${alerts.length} alertas ativos exigem ação`}</strong>
          <span>Exibindo apenas itens que precisam de atenção. Limites e silêncio em Configurações → Notificações.</span>
        </div>
      </div>
      <div class="alert-chips">
        {#each alerts as a}
          <span class="vl-badge vl-badge-red">{a.text}</span>
        {/each}
      </div>
    </div>
  {/if}

  <div class="page-head">
    <div>
      <h1>Visão Geral</h1>
      <p>{s ? `Host ${s.hostname} · ${list.length} containers` : 'Sem dados do host'}</p>
    </div>
  </div>

  <div class="hosts-grid">
    {#if s}
      <div class="host-panel vl-glass">
        <div class="host-top">
          <div class="host-id">
            <Server size={20} />
            <div>
              <div class="host-title">{s.hostname}</div>
              <div class="host-sub">{s.cpu_model} · {s.cpu_cores} núcleos</div>
            </div>
          </div>
          <span class="vl-badge {alerts.length ? 'vl-badge-amber' : 'vl-badge-green'}">{alerts.length ? 'Atenção' : 'Operacional'}</span>
        </div>

        <div class="host-ip">Ligado há {formatUptime(s.uptime_seconds)}</div>

        <div class="metrics-row">
          <div class="metric-box">
            <span>CPU</span>
            <strong>{s.cpu_percent_est ?? 0}%</strong>
            <div class="bar"><div class="fill" style="width: {s.cpu_percent_est ?? 0}%"></div></div>
          </div>
          <div class="metric-box">
            <span>RAM</span>
            <strong>{memPercent}%</strong>
            <div class="bar"><div class="fill" style="width: {memPercent}%"></div></div>
          </div>
          <div class="metric-box">
            <span>Disco</span>
            <strong class:warn={diskPercent > 75}>{diskPercent}%</strong>
            <div class="bar"><div class="fill" class:warn={diskPercent > 75} style="width: {diskPercent}%"></div></div>
          </div>
        </div>

        <div class="hw-row">
          <button type="button" class="hw-btn" on:click={() => hostDetail.set('sensors')}>
            <Thermometer size={14} />
            <span class="hw-label">Temperatura</span>
            <strong>{s.temp_c != null ? `${s.temp_c} °C` : 'sem sensor'}</strong>
          </button>
          <span class="hw-load">Carga 1 min: {s.load_1m}</span>
        </div>

        <div class="host-foot">
          <button type="button" class="hw-btn disks-btn" on:click={() => hostDetail.set('storage')}>
            {#each s.disks as d}
              <span>{d.device}: {d.percent != null ? `${d.percent}% · ${d.used_gb} de ${d.total_gb} GB` : `${d.size_gb} GB`}</span>
            {/each}
            <span>Ver discos e SMART</span>
          </button>
        </div>
      </div>
    {:else}
      {#if $system.error}<p class="muted">Não foi possível ler o host: {$system.error}</p>{:else}<Loading text="Carregando host…" />{/if}
    {/if}
  </div>

  <div class="ops-bottom">
    <div class="panel vl-glass">
      <div class="panel-head">
        <h3><Container size={16} /> Containers</h3>
        <span>{list.length} no total · {list.length - stopped.length} em execução</span>
      </div>
      <div class="deploy-list">
        {#if platform.stack}
          <PlatformStack stack={platform.stack}>
            <span class="vl-badge" class:vl-badge-green={platform.stack.ok} class:vl-badge-red={!platform.stack.ok}>
              {platform.stack.ok ? 'Rodando' : 'Incompleta'}
            </span>
            <svelte:fragment slot="item" let:c>
              <ContainerShortcuts name={c.name} />
            </svelte:fragment>
          </PlatformStack>
        {/if}
        {#each platform.others as c}
          <div class="deploy-row">
            <button type="button" class="deploy-item open-app" title={`Detalhes e controles de ${c.name}`} on:click={() => openContainer(c.name)}>
              <div>
                <strong>{c.name}</strong>
                <div class="d-host">{c.image} · {c.project}</div>
              </div>
              <span class="vl-badge" class:vl-badge-green={c.status === 'running'} class:vl-badge-red={c.status !== 'running'}>
                {statusLabel(c.status)}
              </span>
            </button>
            <ContainerShortcuts name={c.name} />
          </div>
        {:else}
          {#if $containers.loading}<Loading text="Carregando containers…" />{:else if !platform.stack}<p class="muted">{$containers.data?.error ? `Docker indisponível: ${$containers.data.error}` : 'Nenhum container.'}</p>{/if}
        {/each}
      </div>
    </div>

    <div class="panel vl-glass">
      <div class="panel-head">
        <h3><Rocket size={16} /> Implantações recentes</h3>
        <span>Mudanças salvas no repositório de apps</span>
      </div>
      <div class="deploy-list">
        {#each deploys as d}
          <div class="deploy-item">
            <div>
              <strong>{d.message}</strong>
              <div class="d-host">{d.hash} · {formatWhen(d.date)}</div>
            </div>
          </div>
        {:else}
          <p class="muted">Nenhuma mudança salva no repositório de apps ainda.</p>
        {/each}
      </div>
    </div>
  </div>
</section>


<style>
  .open-app { width: 100%; border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .open-app:hover { background: var(--vl-surface-hover); }
  .deploy-row { display: flex; align-items: center; gap: 8px; }
  .deploy-row > .open-app { flex: 1; min-width: 0; }
  .hw-btn { display: inline-flex; align-items: center; gap: 5px; padding: 0; border: 0; background: none; color: inherit; font: inherit; cursor: pointer; }
  .disks-btn { flex-direction: column; align-items: flex-start; }
  .hw-btn:hover { text-decoration: underline; }
  .page {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .alert-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 16px;
    border-radius: 12px;
    border-color: var(--vl-red);
    background: linear-gradient(var(--vl-red-soft), var(--vl-red-soft)), var(--vl-surface);
    gap: 12px;
    flex-wrap: wrap;
  }

  .alert-left {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 13px;
  }

  .alert-left span {
    display: block;
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .alert-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .page-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .page-head h1 {
    margin: 0;
    font-size: 24px;
  }

  .page-head p {
    margin: 3px 0 0;
    font-size: 13px;
    color: var(--vl-text-muted);
  }

  .head-actions {
    display: flex;
    gap: 8px;
  }

  .hosts-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr));
    gap: 14px;
  }

  .host-panel {
    padding: 16px;
    border-radius: 14px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .host-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .host-id {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .host-title {
    font-size: 15px;
    font-weight: 700;
  }

  .host-sub {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .host-ip {
    font-size: 12px;
    color: var(--vl-text-dim);
  }

  .metrics-row {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
  }

  .metric-box span {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .metric-box strong {
    display: block;
    font-size: 20px;
    margin: 2px 0 6px;
  }

  .metric-box strong.warn {
    color: var(--vl-red);
  }

  .bar {
    height: 4px;
    border-radius: 99px;
    background: var(--vl-border);
    overflow: hidden;
  }

  .fill {
    height: 100%;
    background: var(--vl-accent);
  }

  .fill.warn {
    background: var(--vl-red);
  }

  .hw-row {
    display: flex;
    gap: 16px;
    font-size: 12px;
    color: var(--vl-text-muted);
    padding-top: 8px;
    border-top: 1px solid var(--vl-border);
  }

  .hw-row span {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }

  .host-foot {
    font-size: 12px;
    color: var(--vl-text-dim);
  }

  .ops-bottom {
    display: grid;
    grid-template-columns: 1.2fr 1fr;
    gap: 14px;
  }

  .panel {
    padding: 16px;
    border-radius: 14px;
  }

  .panel-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 12px;
  }

  .panel-head h3 {
    margin: 0;
    font-size: 15px;
    display: inline-flex;
    align-items: center;
    gap: 7px;
  }

  .panel-head span {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .chart-placeholder {
    height: 150px;
    border-radius: 10px;
    background: var(--vl-inset);
    overflow: hidden;
  }

  .chart-placeholder svg {
    width: 100%;
    height: 100%;
  }

  .deploy-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .deploy-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 13px;
  }

  .ver {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .d-host {
    font-size: 12px;
    color: var(--vl-text-dim);
  }

  @media (max-width: 1100px) {
    .ops-bottom {
      grid-template-columns: 1fr;
    }
  }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .hosts-grid, :global(.mobile-shell) .ops-bottom { grid-template-columns: minmax(0, 1fr); }
  :global(.mobile-shell) .alert-chips { flex-wrap: wrap; }
  :global(.mobile-shell) .deploy-item, :global(.mobile-shell) .host-top { gap: 12px; }
  :global(.mobile-shell) .deploy-item > div { min-width: 0; overflow-wrap: anywhere; }
  :global(.mobile-shell) .panel-head { flex-wrap: wrap; gap: 2px 12px; }
</style>
