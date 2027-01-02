<script>
  // Visão Geral operacional padrão. Todas as fontes são APIs reais do painel;
  // serviço ou leitura que não existe aparece vazio, nunca com dado de exemplo.
  import { onDestroy, onMount } from 'svelte';
  import { locale, t } from '../../lib/i18n.js';
  import {
    AlertTriangle, ArrowRight, CheckCircle2, ChevronRight, Clock3, Database,
    Fan, Laptop, Plus, RefreshCw, RotateCcw, Server, ShieldCheck,
    Thermometer, XCircle,
  } from 'lucide-svelte';
  import { api } from '../../lib/api.js';
  import {
    activity, alerts as alertStore, appBackups, backups, containers, history,
    installedApps, isAdmin, network, smart, system,
  } from '../../lib/live.js';
  import { groupAlerts } from '../../lib/alerts.js';
  import { backupSummary, formatSize } from '../../lib/backup.js';
  import { formatUptime } from '../../lib/host.js';
  import {
    areaPath, clampPercent, deploymentItems, networkRates, nextBackupSlot,
    percentOf, resolvedLastWeek, sparkline,
  } from '../../lib/overview.js';
  import { activeRoute, hostDetail, openAppPanel, settingsSection } from '../store.js';
  import Loading from '../../components/Loading.svelte';
  import Collapsible from '../../components/Collapsible.svelte';
  import { countBadge } from '../../lib/collapse.js';

  let period = '24h';
  let metricsData = null;
  let metricsError = '';
  let metricsLoading = true;
  let servers = [];
  let serversLoaded = false;
  let serversRequested = false;
  let alertHistory = [];
  let timer;

  async function loadMetrics() {
    metricsLoading = true;
    try {
      metricsData = await api(`/api/metrics?period=${period}`);
      metricsError = '';
    } catch (e) {
      metricsError = e.message || $t('ov.metricsUnavailable');
    } finally {
      metricsLoading = false;
    }
  }

  async function loadServers(force = false) {
    if (!$isAdmin) { serversLoaded = true; return; }
    if (serversRequested && !force) return;
    serversRequested = true;
    try {
      servers = (await api('/api/hosts')).hosts ?? [];
    } catch {
      servers = [];
    } finally {
      serversLoaded = true;
    }
  }

  async function loadAlertHistory() {
    try {
      alertHistory = (await api('/api/alerts/history?limit=100')).alerts ?? [];
    } catch {
      alertHistory = [];
    }
  }

  onMount(() => {
    loadMetrics();
    loadServers();
    loadAlertHistory();
    timer = setInterval(() => { loadMetrics(); loadServers(true); loadAlertHistory(); }, 60000);
  });
  onDestroy(() => clearInterval(timer));

  function setPeriod(next) {
    if (period === next) return;
    period = next;
    loadMetrics();
  }

  $: if ($isAdmin && !serversRequested) loadServers();
  $: s = $system.data;
  $: containerList = $containers.data?.containers ?? [];
  $: running = containerList.filter((c) => c.status === 'running').length;
  $: failed = containerList.filter((c) => ['dead', 'exited'].includes(c.status) && c.exit_code).length;
  $: stopped = Math.max(0, containerList.length - running - failed);
  $: groupedAlerts = groupAlerts($alertStore.data?.alerts ?? []);
  $: resolvedCount = resolvedLastWeek(alertHistory);
  $: deploys = deploymentItems($activity.data?.activity ?? [], $history.data?.history ?? [], 4, {
    failed: $t('ov.deployFailed'), success: $t('ov.deploySuccess'), recorded: $t('ov.deployRecorded'),
    gitChange: $t('ov.deployGitChange'), appsRepo: $t('ov.deployAppsRepo'),
  });
  $: series = metricsData?.series ?? {};
  $: cpuPoints = series.cpu?.points ?? [];
  $: memoryPoints = series.memory?.points ?? [];
  $: metricRx = series.rx?.points ?? [];
  $: metricTx = series.tx?.points ?? [];
  $: liveRates = networkRates($network.data?.history ?? []);
  $: chartRx = metricRx.length > 1 ? metricRx : liveRates.map((p) => [p.t, p.rx]);
  $: chartTx = metricTx.length > 1 ? metricTx : liveRates.map((p) => [p.t, p.tx]);
  $: currentRate = liveRates.at(-1) ?? null;
  $: maxRate = Math.max(1, ...chartRx.map((p) => p[1] || 0), ...chartTx.map((p) => p[1] || 0));
  $: updatedAt = s?.sampled_at ? new Date(s.sampled_at * 1000) : null;
  $: remoteServers = servers.filter((server) => !server.local);
  $: hostCount = 1 + remoteServers.length;
  $: smartReads = ($smart.data?.disks ?? []).filter((d) => d.state === 'ok');
  $: smartLabel = !$smart.data?.available ? $t('ov.noReading')
    : smartReads.length && smartReads.every((d) => d.healthy === true) ? 'OK'
    : smartReads.length ? $t('ov.attention') : $t('ov.noReading');
  $: primaryDisk = (s?.disks ?? []).find((d) => d.percent != null) ?? s?.disks?.[0] ?? null;
  $: localHost = s ? {
    id: 'local',
    name: s.hostname || 'Host',
    subtitle: [s.cpu_model, s.cpu_cores ? $t('ov.cores').replace('{count}', s.cpu_cores) : ''].filter(Boolean).join(' · '),
    online: !$system.error,
    local: true,
    address: $network.data?.lan_ip || $network.data?.tailscale_ip || '',
    uptime: s.uptime_seconds,
    cpu: clampPercent(s.cpu_percent_est),
    cpuDetail: s.cpu_model || '',
    memUsed: s.mem_used_gb,
    memTotal: s.mem_total_gb,
    diskUsed: primaryDisk?.used_gb,
    diskTotal: primaryDisk?.total_gb,
    diskLabel: primaryDisk ? [primaryDisk.model || primaryDisk.type, primaryDisk.device].filter(Boolean).join(' · ') : '',
    temp: s.temp_c,
    fan: s.fans?.[0]?.rpm,
    smart: smartLabel,
    load: s.load_1m,
    containers: { running, total: containerList.length, failed },
    apps: $installedApps.data?.length ?? null,
  } : null;
  $: hostCards = [
    ...(localHost ? [localHost] : []),
    ...remoteServers.map((server) => ({
      id: server.id,
      name: server.name,
      subtitle: server.online
        ? `${$t('ov.peripheryAgent')}${server.agent?.version ? ` ${server.agent.version}` : ''}`
        : $t('ov.peripheryNoResponse'),
      online: server.online,
      local: false,
      address: hostFromAddress(server.address),
      uptime: null,
      cpu: clampPercent(server.cpu_perc),
      cpuDetail: '',
      memUsed: server.mem_used_gb,
      memTotal: server.mem_total_gb,
      diskUsed: server.disk_used_gb,
      diskTotal: server.disk_total_gb,
      diskLabel: '',
      temp: null,
      fan: null,
      smart: $t('ov.noReading'),
      load: null,
      containers: server.containers ? { ...server.containers, failed: 0 } : null,
      apps: server.apps,
    })),
  ];

  $: backupApps = $appBackups.data?.apps ?? [];
  $: backup = $appBackups.data ? backupSummary(backupApps, {
    title: $t('ov.backupTitle'), noApps: $t('ov.backupNoApps'), failedIn: $t('ov.backupFailedIn'),
    warnedIn: $t('ov.backupWarnedIn'), newest: $t('ov.backupNewest'), noCopy: $t('ov.backupNoCopy'),
    badgeFailed: $t('ov.backupBadgeFailed'), badgeOk: $t('ov.backupBadgeOk'), badgeIncomplete: $t('ov.backupBadgeIncomplete'),
    formatWhen: (iso) => new Date(iso).toLocaleString($locale, { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }),
  }) : null;
  $: lastAppBackup = backupApps
    .filter((a) => a.last)
    .sort((a, b) => Date.parse(b.last.at) - Date.parse(a.last.at))[0] ?? null;
  $: configBackups = $backups.data?.backups ?? [];
  $: nextSlot = nextBackupSlot(backupApps, $appBackups.data?.settings ?? {});
  $: scheduledApps = backupApps.filter((a) => a.frequency !== 'off').length;
  $: lastRestore = ($activity.data?.activity ?? []).find((a) => /restaurad/i.test(a.detail || ''));
  $: backupJob = $appBackups.data?.job ?? null;
  $: backupQueue = $appBackups.data?.queue ?? [];

  function hostFromAddress(address) {
    if (!address) return '';
    try { return new URL(address).hostname; } catch { return address; }
  }

  $: number = (value, digits = 0) => Number.isFinite(value)
    ? value.toLocaleString($locale, { minimumFractionDigits: digits, maximumFractionDigits: digits })
    : '—';
  $: gb = (value) => Number.isFinite(value) ? `${number(value, value >= 100 ? 0 : 1)} GB` : '—';
  $: rate = (bytes) => {
    if (!Number.isFinite(bytes)) return '—';
    const mbps = (bytes * 8) / 1e6;
    return mbps >= 1 ? `${number(mbps, mbps >= 100 ? 0 : 1)} Mb/s` : `${Math.round((bytes * 8) / 1e3)} kb/s`;
  };
  $: when = (value) => {
    if (!value) return '';
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? '' : date.toLocaleString($locale, {
      day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
    });
  };
  $: clock = (date) => date ? date.toLocaleTimeString($locale, { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '—';

  function openSettings(section) {
    settingsSection.set(section);
    activeRoute.set('configuracoes');
  }

  function openAlert(a, tab = 'geral') {
    const app = ($installedApps.data ?? []).find((item) => item.key === a.app || item.id === a.app || item.name === a.app);
    if (a.kind === 'backup' && $isAdmin) openSettings('backup');
    else if (a.kind === 'disk' || a.kind === 'smart') { activeRoute.set('operacao'); hostDetail.set('storage'); }
    else if (a.kind === 'temp') { activeRoute.set('operacao'); hostDetail.set('sensors'); }
    else if (app) openAppPanel(app, tab);
    else activeRoute.set('operacao');
  }

  function refreshAll() {
    system.refresh();
    containers.refresh();
    network.refresh();
    alertStore.refresh();
    activity.refresh();
    history.refresh();
    backups.refresh();
    appBackups.refresh();
    smart.refresh();
    loadMetrics();
    loadServers();
    loadAlertHistory();
  }
</script>

<section class="overview">
  <div class="overview-grid">
    <div class="main-column">
      <header class="page-head">
        <div>
          <h1>{$t('nav.overview')}</h1>
          <p>
            {hostCount === 1 ? $t('ov.subtitleOne') : $t('ov.subtitleMany').replace('{count}', hostCount)}
            {#if updatedAt} · {$t('ov.updatedAt').replace('{time}', clock(updatedAt))}{/if}
          </p>
        </div>
        <div class="head-actions">
          <div class="period" role="group" aria-label={$t('ov.periodAria')}>
            {#each [['24h', '24h'], ['7d', '7d'], ['30d', '30d']] as [id, label]}
              <button type="button" class:active={period === id} aria-pressed={period === id} on:click={() => setPeriod(id)}>{label}</button>
            {/each}
          </div>
          <button type="button" class="head-btn" on:click={refreshAll}>
            <RefreshCw size={14} /> {$t('ov.lastUpdate').replace('{time}', clock(updatedAt))}
          </button>
          {#if $isAdmin}
            <button type="button" class="head-btn" on:click={() => openSettings('administracao')}>
              <Plus size={15} /> {$t('ov.addHost')}
            </button>
          {/if}
        </div>
      </header>

      <div class="hosts-grid">
        {#each hostCards as host (host.id)}
          <article class="host-card panel">
            <div class="host-head">
              <span class="host-icon">{#if host.local}<Laptop size={24} />{:else}<Database size={24} />{/if}</span>
              <div class="host-title">
                <h2>{host.name}</h2>
                <p>{host.subtitle || $t('ov.noHostDescription')}</p>
              </div>
              <span class="state-badge" class:ok={host.online && !groupedAlerts.length} class:attention={host.online && groupedAlerts.length} class:down={!host.online}>
                <span class="vl-dot {host.online ? (groupedAlerts.length ? 'vl-dot-amber' : 'vl-dot-green') : 'vl-dot-red'}"></span>
                {host.online ? (groupedAlerts.length ? $t('ov.attention') : $t('ov.operational')) : $t('ov.offline')}
              </span>
            </div>

            <div class="host-meta">
              {#if host.address}<span>⌁ {host.address}</span>{/if}
              {#if host.uptime}<span><Clock3 size={13} /> {$t('ov.uptime').replace('{value}', formatUptime(host.uptime))}</span>{/if}
              {#if !host.address && !host.uptime}<span>{$t('ov.noAddressUptime')}</span>{/if}
            </div>

            <div class="metrics">
              <div class="metric">
                <span>CPU</span>
                <strong>{host.cpu == null ? '—' : `${number(host.cpu)}%`}</strong>
                {#if host.local && cpuPoints.length > 1}
                  <svg class="spark cpu" viewBox="0 0 260 54" preserveAspectRatio="none" role="img" aria-label={$t('ov.cpuHistory')}>
                    <path class="spark-area" d={areaPath(cpuPoints, 260, 54, 100)} />
                    <path class="spark-line" d={sparkline(cpuPoints, 260, 54, 100)} />
                  </svg>
                {:else}
                  <div class="metric-empty">{$t('ov.noHistory')}</div>
                {/if}
                <small>{host.cpuDetail || $t('ov.noModel')}</small>
              </div>

              <div class="metric">
                <span>RAM</span>
                <strong>{percentOf(host.memUsed, host.memTotal) == null ? '—' : `${number(percentOf(host.memUsed, host.memTotal))}%`}</strong>
                <div class="bar"><i style="width: {percentOf(host.memUsed, host.memTotal) ?? 0}%"></i></div>
                <small>{gb(host.memUsed)} {$t('ov.of')} {gb(host.memTotal)}</small>
                {#if host.local && memoryPoints.length > 1}
                  <svg class="spark memory" viewBox="0 0 260 34" preserveAspectRatio="none" role="img" aria-label={$t('ov.memoryHistory')}>
                    <path class="spark-line" d={sparkline(memoryPoints, 260, 34, 100)} />
                  </svg>
                {/if}
              </div>

              <div class="metric">
                <span>{$t('ov.disk')}</span>
                <strong class:danger={(percentOf(host.diskUsed, host.diskTotal) ?? 0) >= 75}>
                  {percentOf(host.diskUsed, host.diskTotal) == null ? '—' : `${number(percentOf(host.diskUsed, host.diskTotal))}%`}
                </strong>
                <div class="bar" class:danger={(percentOf(host.diskUsed, host.diskTotal) ?? 0) >= 75}>
                  <i style="width: {percentOf(host.diskUsed, host.diskTotal) ?? 0}%"></i>
                </div>
                <small>{gb(host.diskUsed)} {$t('ov.of')} {gb(host.diskTotal)}{host.diskLabel ? ` · ${host.diskLabel}` : ''}</small>
              </div>
            </div>

            <div class="hardware">
              <button type="button" disabled={!host.local} on:click={() => hostDetail.set('sensors')}>
                <Thermometer size={17} />
                <span>{$t('ov.temperature')}</span>
                <strong class:danger={host.temp >= 85}>{host.temp == null ? $t('ov.noSensor') : `${number(host.temp)} °C`}</strong>
              </button>
              <div>
                <Fan size={17} />
                <span>{$t('ov.fan')}</span>
                <strong>{host.fan == null ? $t('ov.noSensor') : `${number(host.fan)} rpm`}</strong>
              </div>
              <button type="button" disabled={!host.local} on:click={() => hostDetail.set('storage')}>
                <ShieldCheck size={17} />
                <span>SMART</span>
                <strong class:ok={host.smart === 'OK'} class:danger={host.smart === $t('ov.attention')}>{host.smart}</strong>
              </button>
              <div class="load-box">
                {#if host.local && cpuPoints.length > 1}
                  <svg class="spark load" viewBox="0 0 260 54" preserveAspectRatio="none" role="img" aria-label={$t('ov.loadChartAria')}>
                    <path class="spark-line" d={sparkline(cpuPoints, 260, 54, 100)} />
                  </svg>
                {:else}
                  <span class="load-empty">{$t('ov.noChart')}</span>
                {/if}
                <small>{$t('ov.cpuLoad')}{host.load == null ? '' : ` · ${number(host.load, 2)}`}</small>
              </div>
            </div>

            <footer class="host-foot">
              <span>
                {#if host.containers}
                  Containers {host.containers.running}/{host.containers.total}
                {:else}
                  {$t('ov.containersNoReading')}
                {/if}
                {#if host.apps != null} · Apps {host.apps}{/if}
                <small class="host-capacity">VMs — · CTs — · vCPU — <span>{$t('ov.noSource')}</span></small>
              </span>
              <button type="button" on:click={() => activeRoute.set(host.local ? 'operacao' : 'gitops')}>
                {$t('ov.seeHost')} <ArrowRight size={14} />
              </button>
            </footer>
          </article>
        {:else}
          <article class="host-card panel empty-host">
            {#if $system.loading}<Loading text={$t('ov.loadingHost')} />
            {:else}<p>{$t('ov.noHostData')} {$system.error || ''}</p>{/if}
          </article>
        {/each}

        {#if hostCards.length === 1 && serversLoaded}
          <article class="host-card panel empty-host">
            <Server size={28} />
            <h2>{$t('ov.noOtherHost')}</h2>
            <p>{$t('ov.noOtherHostHint')}</p>
            {#if $isAdmin}
              <button type="button" class="outline-btn" on:click={() => openSettings('administracao')}>
                <Plus size={15} /> {$t('ov.addHost')}
              </button>
            {/if}
          </article>
        {/if}
      </div>

      <div class="bottom-grid">
        <article class="panel network-panel">
          <Collapsible id="visao-rede" title={$t('ov.networkActivity')} badge={`${$t('ov.aggregatedTraffic')} · ${hostCount} ${hostCount === 1 ? 'host' : 'hosts'}`}>
            <button slot="actions" type="button" class="text-link" on:click={() => $isAdmin ? openSettings('rede') : activeRoute.set('operacao')}>
              {$t('alert.seeDetails')} <ArrowRight size={14} />
            </button>
          <div class="network-legend">
            <span><i class="rx"></i> Download {rate(currentRate?.rx)}</span>
            <span><i class="tx"></i> Upload {rate(currentRate?.tx)}</span>
          </div>
          {#if chartRx.length > 1 || chartTx.length > 1}
            <svg class="network-chart" viewBox="0 0 720 190" preserveAspectRatio="none" role="img" aria-label={$t('ov.networkChartAria')}>
              {#each [0.25, 0.5, 0.75] as y}
                <line x1="0" x2="720" y1={190 * y} y2={190 * y} />
              {/each}
              <path class="net-area" d={areaPath(chartRx, 720, 190, maxRate)} />
              <path class="net-line rx" d={sparkline(chartRx, 720, 190, maxRate)} />
              <path class="net-line tx" d={sparkline(chartTx, 720, 190, maxRate)} />
            </svg>
            <div class="chart-axis">
              <span>{period === '24h' ? $t('ov.ago24h') : period === '7d' ? $t('ov.ago7d') : $t('ov.ago30d')}</span>
              <span>{$t('ov.peak').replace('{rate}', rate(maxRate))}</span>
              <span>{$t('ov.now')}</span>
            </div>
          {:else}
            <div class="empty-block">
              {metricsLoading ? $t('ov.readingNetwork') : metricsError || $t('ov.noNetworkSamples')}
            </div>
          {/if}
          </Collapsible>
        </article>

        <article class="panel containers-panel">
          <Collapsible id="visao-containers" title={$t('ov.containersByHost')} badge={`${$t('ov.containersBadge').replace('{running}', running).replace('{stopped}', stopped)}${failed ? $t('ov.containersBadgeFailed').replace('{failed}', failed) : ''}`} forceOpen={failed > 0}>
          <div class="container-bars">
            {#each hostCards as host (host.id)}
              <div class="container-row">
                <span class="container-host">{host.name}</span>
                {#if host.containers}
                  <div class="container-track" aria-label={$t('ov.runningOfAria').replace('{running}', host.containers.running).replace('{total}', host.containers.total)}>
                    <i class="running" style="width: {host.containers.total ? (100 * host.containers.running) / host.containers.total : 0}%"></i>
                    <i class="failed" style="width: {host.containers.total ? (100 * (host.containers.failed || 0)) / host.containers.total : 0}%"></i>
                  </div>
                  <strong>{host.containers.running} / {host.containers.total}</strong>
                {:else}
                  <span class="no-reading">{$t('ov.noReading')}</span>
                  <strong>—</strong>
                {/if}
              </div>
            {:else}
              <p class="empty-text">{$t('ov.noHostContainers')}</p>
            {/each}
          </div>
          <div class="container-legend">
            <span><i class="running"></i> {$t('ov.running')}</span>
            <span><i class="stopped"></i> {$t('ov.stopped')}</span>
            <span><i class="failed"></i> {$t('ov.withFailure')}</span>
          </div>
          <button type="button" class="outline-btn wide" on:click={() => activeRoute.set('gitops')}>
            {$t('ov.seeContainersApps')} <ChevronRight size={15} />
          </button>
          </Collapsible>
        </article>
      </div>
    </div>

    <aside class="side-column">
      <article class="panel side-panel">
        <Collapsible id="visao-alertas" title={$t('ov.alerts')} badge={countBadge(groupedAlerts.length)} forceOpen={groupedAlerts.length > 0}>
          <button slot="actions" type="button" class="text-link" on:click={() => activeRoute.set('operacao')}>{$t('ov.seeAll')} <ArrowRight size={14} /></button>
        <div class="side-list">
          {#each groupedAlerts.slice(0, 4) as a (a.subject)}
            <div class="alert-item">
              <AlertTriangle size={17} />
              <div>
                <strong>{a.text}{#if a.count > 1} <span>×{a.count}</span>{/if}</strong>
                <p>{[a.app, when(a.latest || a.since)].filter(Boolean).join(' · ') || $t('ov.activeAlert')}</p>
                <div class="item-actions">
                  <button type="button" on:click={() => openAlert(a, 'logs')}>{$t('ov.seeLog')}</button>
                  <button type="button" class="danger-outline" on:click={() => openAlert(a)}>{$t('alert.seeDetails')}</button>
                </div>
              </div>
            </div>
          {:else}
            <p class="empty-text">{$t('ov.noActiveAlerts')}</p>
          {/each}
        </div>
        <button type="button" class="resolved-row" on:click={() => activeRoute.set('historico')}>
          <span>{$t('ov.resolvedAlerts')}</span>
          <strong>{resolvedCount}</strong>
          <ChevronRight size={15} />
        </button>
        </Collapsible>
      </article>

      <article class="panel side-panel">
        <Collapsible id="visao-implantacoes" title={$t('ov.recentDeploys')} defaultOpen={false}>
          <button slot="actions" type="button" class="text-link" on:click={() => activeRoute.set('historico')}>{$t('ov.seeHistory')} <ArrowRight size={14} /></button>
        <div class="side-list">
          {#each deploys as deploy (deploy.id)}
            <div class="deploy-item">
              <span class="deploy-icon" class:failed={deploy.state === 'failed'} class:recorded={deploy.state === 'recorded'}>
                {#if deploy.state === 'failed'}<XCircle size={17} />
                {:else if deploy.state === 'success'}<CheckCircle2 size={17} />
                {:else}<Clock3 size={17} />{/if}
              </span>
              <div>
                <strong>{deploy.name}</strong>
                <p>{deploy.detail}</p>
              </div>
              <div class="deploy-meta">
                <span>{when(deploy.time)}</span>
                <small class:failed={deploy.state === 'failed'} class:success={deploy.state === 'success'}>{deploy.label}</small>
              </div>
            </div>
          {:else}
            <p class="empty-text">{$t('ov.noDeploys')}</p>
          {/each}
        </div>
        <button type="button" class="outline-btn wide" on:click={() => activeRoute.set($isAdmin ? 'loja' : 'gitops')}>
          {$t('ov.newDeploy')}
        </button>
        </Collapsible>
      </article>

      <article class="panel side-panel backup-panel">
        <header class="panel-head">
          <h2>{$t('ov.backupRestore')}</h2>
          {#if $isAdmin}
            <button type="button" class="text-link" on:click={() => openSettings('backup')}>
              {$t('ov.manageBackups')} <ArrowRight size={14} />
            </button>
          {/if}
        </header>

        {#if backup}
          <div class="backup-grid">
            <div>
              <span><ShieldCheck size={14} /> {$t('ov.lastBackup')}</span>
              <strong class:danger={lastAppBackup?.last?.state === 'failed'}>
                {lastAppBackup ? when(lastAppBackup.last.at) : configBackups[0]?.created || $t('ov.none')}
              </strong>
              <small>{lastAppBackup ? `${lastAppBackup.app} · ${lastAppBackup.last.state === 'failed' ? $t('ov.backupFailed') : formatSize(lastAppBackup.last.size, $locale, $t('ov.sizeUnknown'))}` : backup.text}</small>
            </div>
            <div>
              <span><Clock3 size={14} /> {$t('ov.nextBackup')}</span>
              <strong>{nextSlot ? when(nextSlot) : $t('ov.noSchedule')}</strong>
              <small>{scheduledApps ? $t('ov.scheduledApps').replace('{scheduled}', scheduledApps).replace('{total}', backupApps.length) : $t('ov.noScheduledApps')}</small>
            </div>
            <div>
              <span><CheckCircle2 size={14} /> {$t('ov.lastRestore')}</span>
              <strong>{lastRestore ? when(lastRestore.time) : $t('ov.noRecord')}</strong>
              <small>{lastRestore?.detail || $t('ov.noRestoreRecord')}</small>
            </div>
          </div>

          <div class="backup-progress">
            <div>
              <span>{backupJob ? $t('ov.backupRunning').replace('{app}', backupJob.app) : backup.title}</span>
              <strong class:danger={backup.tone === 'red'} class:ok={backup.tone === 'green'}>{backup.badge}</strong>
            </div>
            <div class="bar" class:danger={backup.tone === 'red'}>
              <i style="width: {backupJob?.percent ?? (backupApps.length ? (100 * backupApps.filter((a) => a.last_ok).length) / backupApps.length : 0)}%"></i>
            </div>
            <p>
              {backup.text}
              {#if backupQueue.length} · {$t('ov.inQueue').replace('{count}', backupQueue.length)}{/if}
              {#if configBackups.length} · {$t('ov.configBackups').replace('{count}', configBackups.length)}{/if}
            </p>
          </div>
        {:else}
          <p class="empty-text">{$appBackups.loading ? $t('ov.readingBackups') : $t('ov.backupsUnavailable')}</p>
        {/if}

        <div class="backup-actions">
          {#if $isAdmin}
            <button type="button" class="danger-outline" on:click={() => openSettings('backup')}>
              <RotateCcw size={14} /> {$t('ov.restoreBackup')}
            </button>
            <button type="button" class="outline-btn" on:click={() => openSettings('backup')}>{$t('ov.seePolicy')}</button>
          {/if}
          <span>{backupApps.length ? $t('ov.appsGoodCopy').replace('{good}', backupApps.filter((a) => a.last_ok).length).replace('{total}', backupApps.length) : $t('ov.noBackupApps')}</span>
        </div>
      </article>
    </aside>
  </div>
</section>

<style>
  .overview { min-width: 0; padding: 18px; }
  .overview-grid {
    display: grid; grid-template-columns: minmax(0, 1fr) 370px; gap: 14px; align-items: start;
  }
  .main-column, .side-column { min-width: 0; display: flex; flex-direction: column; gap: 14px; }
  .panel {
    border: 1px solid var(--vl-border); border-radius: 9px;
    background: var(--vl-surface); box-shadow: 0 10px 28px rgba(0, 0, 0, .18);
    backdrop-filter: blur(var(--vl-blur));
    -webkit-backdrop-filter: blur(var(--vl-blur));
  }
  .page-head {
    display: flex; align-items: flex-end; justify-content: space-between; gap: 18px; flex-wrap: wrap;
  }
  .page-head h1 { margin: 0; font-size: 25px; line-height: 1.1; letter-spacing: -.025em; }
  .page-head p { margin: 5px 0 0; color: var(--vl-text-muted); font-size: 12px; }
  .head-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .period {
    display: flex; padding: 3px; border: 1px solid var(--vl-border); border-radius: 7px;
    background: var(--vl-inset);
  }
  .period button {
    min-width: 42px; min-height: 30px; padding: 4px 10px; border: 0; border-radius: 5px;
    background: transparent; color: var(--vl-text-muted); font: inherit; font-size: 12px; font-weight: 650; cursor: pointer;
  }
  .period button.active { background: #202936; color: var(--vl-text); box-shadow: inset 0 0 0 1px var(--vl-border-strong); }
  .head-btn, .outline-btn, .danger-outline {
    min-height: 36px; display: inline-flex; align-items: center; justify-content: center; gap: 7px;
    padding: 7px 12px; border: 1px solid var(--vl-border-strong); border-radius: 7px;
    background: var(--vl-inset); color: var(--vl-text); font: inherit; font-size: 12px; font-weight: 600; cursor: pointer;
  }
  .head-btn:hover, .outline-btn:hover { background: var(--vl-surface-hover); }
  .danger-outline { border-color: rgba(239, 68, 68, .45); background: rgba(239, 68, 68, .07); color: #fca5a5; }
  .danger-outline:hover { background: rgba(239, 68, 68, .15); }
  .wide { width: 100%; }

  .hosts-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
  .host-card { min-width: 0; padding: 17px; }
  .host-head { display: flex; align-items: flex-start; gap: 13px; }
  .host-icon {
    flex: none; width: 48px; height: 48px; display: grid; place-items: center;
    border: 1px solid var(--vl-border-strong); border-radius: 8px; color: var(--vl-text-muted);
    background: var(--vl-inset);
  }
  .host-title { flex: 1; min-width: 0; }
  .host-title h2 { margin: 1px 0 3px; font-size: 17px; overflow-wrap: anywhere; }
  .host-title p { margin: 0; color: var(--vl-text-muted); font-size: 11px; overflow-wrap: anywhere; }
  .state-badge {
    flex: none; display: inline-flex; align-items: center; gap: 7px; padding: 5px 9px;
    border-radius: 999px; background: var(--vl-green-soft); color: var(--vl-green);
    font-size: 11px; font-weight: 700;
  }
  .state-badge.attention { background: var(--vl-amber-soft); color: var(--vl-amber); }
  .state-badge.down { background: var(--vl-red-soft); color: var(--vl-red); }
  .host-meta {
    display: flex; flex-wrap: wrap; gap: 8px 18px; margin-top: 13px;
    color: var(--vl-text-muted); font-size: 11px;
  }
  .host-meta span { display: inline-flex; align-items: center; gap: 5px; }
  .metrics {
    display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px;
    margin-top: 18px; padding-bottom: 16px; border-bottom: 1px solid var(--vl-border);
  }
  .metric { min-width: 0; display: flex; flex-direction: column; gap: 5px; }
  .metric > span { color: var(--vl-text-muted); font-size: 11px; font-weight: 650; }
  .metric strong { font-size: 27px; line-height: 1; letter-spacing: -.03em; font-variant-numeric: tabular-nums; }
  .metric small { color: var(--vl-text-muted); font-size: 10px; line-height: 1.4; overflow-wrap: anywhere; }
  .metric-empty {
    height: 54px; display: grid; place-items: center; border: 1px dashed var(--vl-border);
    border-radius: 6px; color: var(--vl-text-dim); font-size: 10px;
  }
  .spark { width: 100%; height: 54px; display: block; }
  .spark.memory { height: 34px; }
  .spark-line { fill: none; stroke-width: 2; vector-effect: non-scaling-stroke; }
  .spark.cpu .spark-line { stroke: #fb4d6d; }
  .spark.cpu .spark-area { fill: rgba(225, 29, 72, .16); }
  .spark.memory .spark-line, .spark.load .spark-line { stroke: #cbd5e1; }
  .bar { height: 5px; margin-top: 8px; border-radius: 999px; background: #252d38; overflow: hidden; }
  .bar i { display: block; height: 100%; border-radius: inherit; background: #94a3b8; }
  .bar.danger i { background: var(--vl-red); }
  .danger { color: var(--vl-red) !important; }
  .ok { color: var(--vl-green) !important; }

  .hardware {
    display: grid; grid-template-columns: repeat(3, minmax(0, .72fr)) minmax(130px, 1.25fr);
    gap: 12px; align-items: center; padding: 14px 0; border-bottom: 1px solid var(--vl-border);
  }
  .hardware > button, .hardware > div:not(.load-box) {
    min-width: 0; display: grid; justify-items: center; gap: 4px; padding: 4px;
    border: 0; background: none; color: var(--vl-text-muted); font: inherit; text-align: center;
  }
  .hardware > button { cursor: pointer; }
  .hardware > button:disabled { cursor: default; opacity: .82; }
  .hardware span { font-size: 10px; }
  .hardware strong { color: var(--vl-text); font-size: 12px; overflow-wrap: anywhere; }
  .load-box { min-width: 0; }
  .load-box small { display: block; margin-top: 3px; color: var(--vl-text-dim); font-size: 10px; text-align: center; }
  .load-empty {
    height: 54px; display: grid; place-items: center; border: 1px dashed var(--vl-border);
    border-radius: 6px; color: var(--vl-text-dim); font-size: 10px;
  }
  .host-foot {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    padding-top: 12px; color: var(--vl-text-muted); font-size: 11px;
  }
  .host-capacity { display: block; margin-top: 4px; color: var(--vl-text-dim); font-size: 10px; }
  .host-capacity span { color: var(--vl-text-dim); }
  .host-foot button, .text-link {
    display: inline-flex; align-items: center; gap: 5px; padding: 4px 0; border: 0;
    background: none; color: var(--vl-text-muted); font: inherit; font-size: 11px; font-weight: 600; cursor: pointer;
  }
  .host-foot button:hover, .text-link:hover { color: var(--vl-text); }
  .empty-host {
    min-height: 280px; display: flex; flex-direction: column; align-items: center; justify-content: center;
    gap: 10px; color: var(--vl-text-muted); text-align: center;
  }
  .empty-host h2 { margin: 0; color: var(--vl-text); font-size: 16px; }
  .empty-host p { max-width: 330px; margin: 0; font-size: 12px; line-height: 1.55; }

  .bottom-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(300px, .85fr); gap: 14px; }
  .network-panel, .containers-panel, .side-panel { padding: 16px; }
  .panel-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 13px; }
  .panel-head h2 { margin: 0; font-size: 15px; letter-spacing: -.015em; }
  .panel-head p { margin: 4px 0 0; color: var(--vl-text-muted); font-size: 11px; }
  .network-legend, .container-legend { display: flex; flex-wrap: wrap; gap: 16px; color: var(--vl-text-muted); font-size: 11px; }
  .network-legend i, .container-legend i {
    display: inline-block; width: 8px; height: 8px; margin-right: 6px; border-radius: 50%;
  }
  .network-legend .rx, .container-legend .running { background: #22c55e; }
  .network-legend .tx, .container-legend .stopped { background: #94a3b8; }
  .container-legend .failed { background: var(--vl-red); }
  .network-chart { width: 100%; height: 190px; display: block; margin-top: 10px; }
  .network-chart line { stroke: rgba(148, 163, 184, .13); stroke-width: 1; }
  .net-area { fill: rgba(34, 197, 94, .18); }
  .net-line { fill: none; stroke-width: 2; vector-effect: non-scaling-stroke; }
  .net-line.rx { stroke: #22c55e; }
  .net-line.tx { stroke: #94a3b8; }
  .chart-axis {
    display: flex; justify-content: space-between; gap: 12px; padding-top: 7px;
    border-top: 1px solid var(--vl-border); color: var(--vl-text-dim); font-size: 10px;
  }
  .empty-block {
    min-height: 190px; display: grid; place-items: center; margin-top: 10px;
    border: 1px dashed var(--vl-border); border-radius: 8px;
    color: var(--vl-text-dim); font-size: 12px; text-align: center; padding: 18px;
  }
  .container-bars { display: grid; gap: 15px; margin: 20px 0; }
  .container-row {
    display: grid; grid-template-columns: minmax(82px, .8fr) minmax(120px, 1.6fr) 52px;
    align-items: center; gap: 12px; font-size: 12px;
  }
  .container-host { min-width: 0; overflow-wrap: anywhere; }
  .container-track {
    height: 17px; display: flex; overflow: hidden; border-radius: 3px; background: #2a333f;
  }
  .container-track i { display: block; height: 100%; }
  .container-track .running { background: #22c55e; }
  .container-track .failed { background: var(--vl-red); }
  .container-row strong { text-align: right; color: var(--vl-text-muted); font-size: 11px; }
  .no-reading { color: var(--vl-text-dim); }
  .container-legend { margin-bottom: 16px; }

  .alert-count {
    display: inline-grid; place-items: center; min-width: 20px; height: 20px; margin-left: 5px;
    padding: 0 6px; border-radius: 999px; background: var(--vl-red-soft); color: var(--vl-red);
    font-size: 11px; vertical-align: 2px;
  }
  .side-list { display: grid; }
  .alert-item, .deploy-item {
    display: flex; gap: 11px; padding: 12px 0; border-top: 1px solid var(--vl-border);
  }
  .alert-item:first-child, .deploy-item:first-child { border-top: 0; padding-top: 2px; }
  .alert-item > :global(.lucide) { flex: none; color: var(--vl-red); margin-top: 1px; }
  .alert-item > div, .deploy-item > div:nth-child(2) { flex: 1; min-width: 0; }
  .alert-item strong, .deploy-item strong { display: block; font-size: 12px; line-height: 1.4; overflow-wrap: anywhere; }
  .alert-item strong span { color: var(--vl-red); }
  .alert-item p, .deploy-item p {
    margin: 3px 0 0; color: var(--vl-text-muted); font-size: 10px; line-height: 1.45; overflow-wrap: anywhere;
  }
  .item-actions { display: flex; justify-content: flex-end; gap: 7px; margin-top: 9px; }
  .item-actions button {
    min-height: 30px; padding: 5px 10px; border: 1px solid var(--vl-border-strong); border-radius: 6px;
    background: var(--vl-inset); color: var(--vl-text-muted); font: inherit; font-size: 11px; font-weight: 600; cursor: pointer;
  }
  .item-actions button.danger-outline { color: #fca5a5; }
  .resolved-row {
    width: 100%; min-height: 42px; display: flex; align-items: center; gap: 9px;
    margin-top: 4px; padding: 9px 0 0; border: 0; border-top: 1px solid var(--vl-border);
    background: none; color: var(--vl-text-muted); font: inherit; font-size: 11px; cursor: pointer;
  }
  .resolved-row span { flex: 1; text-align: left; }
  .resolved-row strong { color: var(--vl-text); }
  .deploy-icon {
    flex: none; width: 30px; height: 30px; display: grid; place-items: center;
    border-radius: 7px; background: var(--vl-green-soft); color: var(--vl-green);
  }
  .deploy-icon.failed { background: var(--vl-red-soft); color: var(--vl-red); }
  .deploy-icon.recorded { background: var(--vl-surface-hover); color: var(--vl-text-muted); }
  .deploy-meta { flex: none; display: grid; justify-items: end; gap: 5px; color: var(--vl-text-dim); font-size: 10px; }
  .deploy-meta small {
    padding: 3px 7px; border-radius: 999px; background: var(--vl-surface-hover);
    color: var(--vl-text-muted); font-size: 9px; font-weight: 700;
  }
  .deploy-meta small.success { background: var(--vl-green-soft); color: var(--vl-green); }
  .deploy-meta small.failed { background: var(--vl-red-soft); color: var(--vl-red); }
  .empty-text { margin: 4px 0 12px; color: var(--vl-text-dim); font-size: 12px; line-height: 1.5; }

  .backup-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
  .backup-grid > div { min-width: 0; }
  .backup-grid span {
    display: flex; align-items: center; gap: 5px; color: var(--vl-text-muted); font-size: 10px;
  }
  .backup-grid strong { display: block; margin: 6px 0 3px; font-size: 13px; overflow-wrap: anywhere; }
  .backup-grid small { display: block; color: var(--vl-text-dim); font-size: 10px; line-height: 1.4; overflow-wrap: anywhere; }
  .backup-progress { margin-top: 16px; padding-top: 13px; border-top: 1px solid var(--vl-border); }
  .backup-progress > div:first-child { display: flex; justify-content: space-between; gap: 12px; font-size: 11px; }
  .backup-progress p { margin: 8px 0 0; color: var(--vl-text-muted); font-size: 10px; line-height: 1.5; }
  .backup-actions {
    display: flex; align-items: center; flex-wrap: wrap; gap: 8px;
    margin-top: 14px; padding-top: 13px; border-top: 1px solid var(--vl-border);
  }
  .backup-actions span { margin-left: auto; color: var(--vl-text-dim); font-size: 10px; text-align: right; }

  @media (max-width: 1380px) {
    .overview-grid { grid-template-columns: minmax(0, 1fr) 330px; }
    .hosts-grid { grid-template-columns: minmax(0, 1fr); }
    .empty-host { min-height: 180px; }
  }
  @media (max-width: 1080px) {
    .overview-grid, .bottom-grid { grid-template-columns: minmax(0, 1fr); }
    .side-column { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; }
    .backup-panel { grid-column: 1 / -1; }
  }
  @media (max-width: 760px) {
    .overview { padding: 12px 10px 18px; }
    .page-head { align-items: flex-start; }
    .page-head h1 { font-size: 23px; }
    .head-actions { width: 100%; }
    .head-btn { min-height: 44px; }
    .period button { min-height: 38px; }
    .hosts-grid, .side-column { grid-template-columns: minmax(0, 1fr); }
    .host-card, .network-panel, .containers-panel, .side-panel { padding: 14px; }
    .metrics { gap: 12px; }
    .metric strong { font-size: 23px; }
    .hardware { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .load-box { grid-column: 1 / -1; }
    .backup-grid { grid-template-columns: minmax(0, 1fr); }
    .item-actions button, .outline-btn, .danger-outline { min-height: 44px; }
    .container-row { grid-template-columns: minmax(70px, .8fr) minmax(100px, 1.4fr) 46px; }
  }
</style>
