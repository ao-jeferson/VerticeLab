<script>
  import { AlertTriangle, Server, Thermometer, Container, Rocket, Shield, Clock, RotateCcw, ChevronRight, Fan } from 'lucide-svelte';
  import { alerts as alertStore, system, containers, history, installedApps, network, backups, smart } from '../../lib/live.js';
  import { matchesText } from '../../lib/search.js';
  import { formatUptime } from '../../lib/host.js';
  import { hostDetail, openAppPanel } from '../store.js';
  import { appOfContainer, statusLabel } from '../../lib/apps.js';
  import { splitPlatform } from '../../lib/stacks.js';
  import { formatWhen } from '../../lib/versions.js';
  import PlatformStack from '../../components/PlatformStack.svelte';
  import ContainerShortcuts from '../../components/ContainerShortcuts.svelte';
  import Loading from '../../components/Loading.svelte';
  import ServersOverview from '../../components/ServersOverview.svelte';
  import AiExplain from '../../components/AiExplain.svelte';
  import SelfhIcon from '../components/SelfhIcon.svelte';
  import { iconSlug } from '../../lib/apps.js';
  import Collapsible from '../../components/Collapsible.svelte';
  import ContainerMenu from '../../components/ContainerMenu.svelte';
  import { countBadge, searchForcesOpen } from '../../lib/collapse.js';
  import { apiPost } from '../../lib/api.js';
  import { groupAlerts } from '../../lib/alerts.js';
  import { classifyContainers } from '../../lib/accessories.js';
  import { prefs, toggleHidden } from '../../lib/prefs.js';
  import { t, locale } from '../../lib/i18n.js';

  // Tudo vem de APIs reais: /api/system, /api/containers, /api/alerts, /api/history, /api/network e /api/backups.
  // Ainda é um host só: o layout de vários hosts entra quando a API listar mais de um.
  $: s = $system.data;
  $: memPercent = s && s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : 0;
  $: disks = s?.disks ?? [];
  $: diskPercent = disks[0]?.percent ?? 0;
  $: list = $containers.data?.containers ?? [];
  // A busca filtra só a lista de containers; a imagem aparece apenas quando é diferente do nome.
  let containerQuery = '';
  // [C15] Acessórios agrupados à parte, com o pai nomeado; [C16] escondidos fora
  // da lista, com contador para revelar. Buscar pelo nome revela os dois.
  let showHidden = false;
  let lastHidden = null;
  $: classified = classifyContainers(list);
  $: annotated = (platform.others ?? []).map((c) => ({ ...c, ...(classified.get(c.name) ?? {}) }));
  $: searching = containerQuery.trim().length > 0;
  $: matches = annotated.filter((c) => matchesText(c.name, containerQuery));
  $: hiddenRows = matches.filter((c) => $prefs.hidden.includes(`c:${c.name}`));
  $: visibleRows = matches.filter((c) => searching || showHidden || !$prefs.hidden.includes(`c:${c.name}`));
  $: otherRows = visibleRows.filter((c) => searching || !c.accessory);
  $: accessoryRows = searching ? [] : visibleRows.filter((c) => c.accessory);
  function hideContainer(c) { toggleHidden(`c:${c.name}`); lastHidden = c.name; }
  const imageDiffers = (c) => (c.image ?? '').split(':')[0] !== c.name;
  $: platform = splitPlatform(list);
  $: running = list.filter((c) => c.status === 'running').length;
  $: alerts = groupAlerts($alertStore.data?.alerts ?? []);
  $: deploys = ($history.data?.history ?? []).slice(0, 4);
  $: backupList = $backups.data?.backups ?? [];
  $: lastBackup = backupList[0];
  // SMART: OK quando todo disco lido pelo smartctl (state ok) diz healthy.
  $: smartReads = ($smart.data?.disks ?? []).filter((d) => d.state === 'ok');
  $: smartOk = smartReads.length > 0 && smartReads.every((d) => d.healthy === true);
  $: netSamples = $network.data?.history ?? [];

  // Taxas de rede (bytes/s) a partir dos contadores acumulados.
  $: rates = netSamples.slice(1).map((p, i) => {
    const prev = netSamples[i];
    const dt = Math.max(1, p.t - prev.t);
    return { t: p.t, rx: Math.max(0, (p.rx - prev.rx) / dt), tx: Math.max(0, (p.tx - prev.tx) / dt) };
  });
  $: maxRate = Math.max(1, ...rates.map((r) => Math.max(r.rx, r.tx)));
  function path(key) {
    if (!rates.length) return '';
    const w = 600, h = 140;
    return rates
      .map((r, i) => `${i ? 'L' : 'M'}${((i / Math.max(1, rates.length - 1)) * w).toFixed(1)},${(h - (r[key] / maxRate) * (h - 8) - 4).toFixed(1)}`)
      .join(' ');
  }
  $: num = (value, digits = 1) => value.toLocaleString($locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  $: fmtRate = (bps) => {
    const mbps = (bps * 8) / 1e6;
    return mbps >= 1 ? `${num(mbps)} Mb/s` : `${Math.round(bps * 8 / 1e3)} kb/s`;
  };
  $: fmtSize = (bytes) => {
    if (bytes >= 1e9) return `${num(bytes / 1e9)} GB`;
    return `${Math.round(bytes / 1e6)} MB`;
  };
  $: statusLabels = {
    running: $t('op.status.running'), exited: $t('op.status.exited'), created: $t('op.status.created'),
    paused: $t('op.status.paused'), restarting: $t('op.status.restarting'), removing: $t('op.status.removing'),
    dead: $t('op.status.dead'),
  };

  let restoreOpen = false;
  let restorePwd = '';
  let restoreMsg = '';
  let restoring = false;
  async function doRestore() {
    restoring = true;
    restoreMsg = '';
    try {
      const r = await apiPost('/api/backups/restore', { name: lastBackup.name, password: restorePwd });
      restoreMsg = r.message || $t('op.restored');
      restoreOpen = false;
    } catch (e) {
      restoreMsg = e.message || $t('op.restoreFailed');
    } finally {
      restorePwd = '';
      restoring = false;
    }
  }

  function openContainer(name) {
    const app = appOfContainer($installedApps.data ?? [], name);
    if (app) openAppPanel(app);
  }
</script>

<section class="page">
  <ServersOverview />
  <div class="page-head">
    <div>
      <h1>{$t('nav.ops')}</h1>
      <p>{s ? $t('op.subtitle').replace('{count}', list.length) : $t('op.noHostData')}</p>
    </div>
  </div>

  <div class="layout">
    <div class="main-col">
      <div class="hosts-grid">
        {#if s}
          <div class="host-panel vl-glass">
            <div class="host-top">
              <div class="host-id">
                <Server size={22} />
                <div>
                  <div class="host-title">{s.hostname}</div>
                  <div class="host-sub">{s.cpu_model} · {$t('ov.cores').replace('{count}', s.cpu_cores)}</div>
                </div>
              </div>
              <span class="vl-badge {alerts.length ? 'vl-badge-amber' : 'vl-badge-green'}">{alerts.length ? $t('ov.attention') : $t('ov.operational')}</span>
            </div>
            <div class="host-ip">{$t('op.uptimeSince').replace('{value}', formatUptime(s.uptime_seconds))}</div>

            <div class="metrics-row">
              <div class="metric-box">
                <span>CPU</span>
                <strong>{s.cpu_percent_est ?? 0}%</strong>
                <div class="bar"><div class="fill" style="width: {s.cpu_percent_est ?? 0}%"></div></div>
              </div>
              <div class="metric-box">
                <span>RAM</span>
                <strong>{memPercent}%</strong>
                <small>{$t('op.memOf').replace('{used}', num(s.mem_used_gb)).replace('{total}', num(s.mem_total_gb))}</small>
                <div class="bar"><div class="fill" style="width: {memPercent}%"></div></div>
              </div>
              <div class="metric-box">
                <span>{$t('ov.disk')}</span>
                <strong class:warn={diskPercent > 75}>{diskPercent}%</strong>
                <small>{disks[0] ? $t('op.memOf').replace('{used}', num(disks[0].used_gb)).replace('{total}', num(disks[0].total_gb)) : $t('op.noDisk')}</small>
                <div class="bar"><div class="fill" class:warn={diskPercent > 75} style="width: {diskPercent}%"></div></div>
              </div>
            </div>

            <div class="hw-row">
              <button type="button" class="hw-btn" on:click={() => hostDetail.set('sensors')}>
                <Thermometer size={14} />
                <span>{$t('ov.temperature')}</span>
                <strong>{s.temp_c != null ? `${num(s.temp_c, 0)} °C` : $t('op.noSensor')}</strong>
              </button>
              {#if s.load_1m != null}<span>{$t('op.load1min')} <strong>{num(s.load_1m, 2)}</strong></span>{/if}
              <span class="hw-fan"><Fan size={14} /> {$t('ov.fan')} <strong>{s.fans?.length ? `${num(s.fans[0].rpm, 0)} rpm` : $t('op.noSensor')}</strong></span>
              <button type="button" class="hw-btn" on:click={() => hostDetail.set('storage')}>
                <span>SMART: {smartOk ? 'OK' : $t('op.smartSeeDisks')}</span>
                <ChevronRight size={14} />
              </button>
            </div>
          </div>
        {:else}
          {#if $system.error}<p class="muted">{$t('op.hostReadError').replace('{error}', $system.error)}</p>{:else}<Loading text={$t('ov.loadingHost')} />{/if}
        {/if}
      </div>

      <div class="ops-bottom">
        <div class="panel vl-glass">
          <Collapsible id="operacao-rede" title={$t('ov.networkActivity')} badge={$t('ov.aggregatedTraffic')}>
          {#if rates.length}
            <div class="legend">
              <span><i class="dot rx"></i> Download {fmtRate(rates[rates.length - 1].rx)}</span>
              <span><i class="dot tx"></i> Upload {fmtRate(rates[rates.length - 1].tx)}</span>
            </div>
            <svg class="chart" viewBox="0 0 600 140" preserveAspectRatio="none" role="img" aria-label={$t('op.networkChartAria')}>
              <path d={path('rx')} class="line rx" />
              <path d={path('tx')} class="line tx" />
            </svg>
          {:else}
            <p class="muted">{$t('op.noNetworkSamples')}</p>
          {/if}
          </Collapsible>
        </div>

        <div class="panel vl-glass">
          <Collapsible id="operacao-containers" title={$t('op.containersByHost')} badge={$t('op.containersBadge').replace('{running}', running).replace('{total}', list.length)} forceOpen={searchForcesOpen(containerQuery)}>
            <Container size={16} slot="icon" />
            <input slot="actions" class="vl-input op-search" type="search" placeholder={$t('op.searchContainer')} aria-label={$t('op.searchContainerAria')} bind:value={containerQuery} />
          <div class="host-bars">
            <div class="host-bar-row">
              <span class="hb-name">{s?.hostname ?? 'Host'}</span>
              <div class="hb-track"><div class="hb-fill" style="width: {list.length ? (100 * running) / list.length : 0}%"></div></div>
              <span class="hb-count">{running} / {list.length}</span>
            </div>
          </div>
          <div class="deploy-list">
            {#if platform.stack}
              <PlatformStack stack={platform.stack}>
                <span class="vl-badge" class:vl-badge-green={platform.stack.ok} class:vl-badge-red={!platform.stack.ok}>
                  {platform.stack.ok ? $t('op.stackRunning') : $t('op.stackIncomplete')}
                </span>
                <svelte:fragment slot="item" let:c>
                  <ContainerShortcuts name={c.name} />
                </svelte:fragment>
              </PlatformStack>
            {/if}
            {#if hiddenRows.length && !searching}
              <button type="button" class="vl-btn vl-btn-sm" aria-pressed={showHidden} on:click={() => (showHidden = !showHidden)}>{$t('grid.hiddenApps')} ({hiddenRows.length})</button>
            {/if}
            {#if lastHidden}
              <p class="undo-bar" role="status"><strong>{lastHidden}</strong> {$t('grid.hiddenMsg')}
                <button type="button" class="vl-btn vl-btn-sm" on:click={() => { toggleHidden(`c:${lastHidden}`); lastHidden = null; }}>{$t('grid.undo')}</button>
                <button type="button" class="vl-btn vl-btn-sm" on:click={() => (lastHidden = null)}>OK</button>
              </p>
            {/if}
            {#each otherRows as c}
              <div class="deploy-row">
                <button type="button" class="deploy-item open-app" title={$t('op.detailsControlsOf').replace('{name}', c.name)} on:click={() => openContainer(c.name)}>
                  <span class="c-icon"><SelfhIcon slug={c.icon || iconSlug(c.image)} alt="" size={26} /></span>
                  <div class="c-who">
                    <strong>{c.name}</strong>
                    {#if c.accessory}<div class="d-host">{c.parent ? `${$t('app.accessoryOf')} ${c.parent}` : $t('app.accessory')}</div>{/if}
                    {#if imageDiffers(c)}<div class="d-host">{c.image}{c.project && c.project !== c.name ? ` · ${c.project}` : ''}</div>{/if}
                  </div>
                  <span class="vl-badge" class:vl-badge-green={c.status === 'running'} class:vl-badge-red={c.status !== 'running'}>
                    {statusLabel(c.status, statusLabels)}
                  </span>
                </button>
                <ContainerMenu name={c.name} hidden={$prefs.hidden.includes(`c:${c.name}`)} onDetails={() => openContainer(c.name)} onToggleHidden={() => ($prefs.hidden.includes(`c:${c.name}`) ? toggleHidden(`c:${c.name}`) : hideContainer(c))} />
                <ContainerShortcuts name={c.name} />
              </div>
            {:else}
              {#if $containers.loading}<Loading text={$t('op.loadingContainers')} />{:else if !platform.stack}<p class="muted">{$containers.data?.error ? $t('op.dockerUnavailable').replace('{error}', $containers.data.error) : $t('op.noContainers')}</p>{/if}
            {/each}
            {#if accessoryRows.length}
              <Collapsible id="operacao-acessorios" title={$t('grid.accessories')} badge={String(accessoryRows.length)} defaultOpen={false}>
                {#each accessoryRows as c}
                  <div class="deploy-row accessory-row">
                    <button type="button" class="deploy-item open-app" title={$t('op.detailsControlsOf').replace('{name}', c.name)} on:click={() => openContainer(c.name)}>
                      <span class="c-icon"><SelfhIcon slug={c.icon || iconSlug(c.image)} alt="" size={26} /></span>
                      <div class="c-who">
                        <strong>{c.name}</strong>
                        <div class="d-host">{c.parent ? `${$t('app.accessoryOf')} ${c.parent}` : $t('app.accessory')}{imageDiffers(c) ? ` · ${c.image}` : ''}</div>
                      </div>
                      <span class="vl-badge" class:vl-badge-green={c.status === 'running'} class:vl-badge-red={c.status !== 'running'}>{statusLabel(c.status, statusLabels)}</span>
                    </button>
                    <ContainerMenu name={c.name} hidden={$prefs.hidden.includes(`c:${c.name}`)} onDetails={() => openContainer(c.name)} onToggleHidden={() => ($prefs.hidden.includes(`c:${c.name}`) ? toggleHidden(`c:${c.name}`) : hideContainer(c))} />
                    <ContainerShortcuts name={c.name} />
                  </div>
                {/each}
              </Collapsible>
            {/if}
          </div>
          </Collapsible>
        </div>
      </div>
    </div>

    <aside class="side-col">
      <div class="panel vl-glass">
        <Collapsible id="operacao-alertas" title={$t('ov.alerts')} badge={String(alerts.length)} forceOpen={alerts.length > 0}>
          <AlertTriangle size={16} slot="icon" />
        <div class="deploy-list">
          {#each alerts as a (a.subject)}
            <div class="side-item">
              <strong>{a.text}{#if a.count > 1} <span class="count">×{a.count}</span>{/if}</strong>
              <AiExplain text={$t('op.alertPanelText').replace('{text}', a.text)} label={$t('op.explainAlert')} />
            </div>
          {:else}
            <p class="muted">{$t('ov.noActiveAlerts')}</p>
          {/each}
        </div>
        </Collapsible>
      </div>

      <div class="panel vl-glass">
        <Collapsible id="operacao-implantacoes" title={$t('ov.recentDeploys')} badge={$t('op.deploysBadge')} defaultOpen={false}>
          <Rocket size={16} slot="icon" />
        <div class="deploy-list">
          {#each deploys as d}
            <div class="side-item">
              <div>
                <strong>{d.message}</strong>
                <div class="d-host">{d.hash} · {formatWhen(d.date, undefined, false, $locale)}</div>
              </div>
            </div>
          {:else}
            <p class="muted">{$t('op.noRepoChanges')}</p>
          {/each}
        </div>
        </Collapsible>
      </div>

      <div class="panel vl-glass">
        <div class="panel-head">
          <h3><Shield size={16} /> {$t('ov.backupRestore')}</h3>
        </div>
        <div class="backup-grid">
          <div>
            <span class="b-label"><Shield size={13} /> {$t('ov.lastBackup')}</span>
            <strong>{lastBackup ? lastBackup.created : $t('ov.none')}</strong>
            <small>{lastBackup ? fmtSize(lastBackup.size) : $t('op.createBackup')}</small>
          </div>
          <div>
            <span class="b-label"><Clock size={13} /> {$t('op.savedBackups')}</span>
            <strong>{backupList.length}</strong>
            <small>{$backups.data?.dir ?? ''}</small>
          </div>
        </div>
        <div class="backup-actions">
          {#if !restoreOpen}
            <button type="button" class="vl-btn" disabled={!lastBackup} on:click={() => { restoreOpen = true; restoreMsg = ''; }}><RotateCcw size={14} /> {$t('ov.restoreBackup')}</button>
            <small class="restore-note">{$t('op.restoreNote')}</small>
          {:else}
            <form class="restore-form" on:submit|preventDefault={doRestore}>
              <small>{$t('op.restoreConfirm')} <strong>{lastBackup?.name}</strong>.</small>
              <input type="password" autocomplete="current-password" bind:value={restorePwd} placeholder={$t('op.yourPassword')} required />
              <div class="restore-buttons">
                <button type="submit" class="vl-btn" disabled={restoring || !restorePwd}>{restoring ? $t('op.restoring') : $t('op.restore')}</button>
                <button type="button" class="vl-btn" on:click={() => { restoreOpen = false; restorePwd = ''; }}>{$t('op.cancel')}</button>
              </div>
              {#if restoreMsg}<small class="restore-msg">{restoreMsg}</small>{/if}
            </form>
          {/if}
        </div>
      </div>
    </aside>
  </div>
</section>

<style>
  .alert-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 16px;
    border-radius: 10px;
    border: 1px solid var(--vl-red);
    background: linear-gradient(var(--vl-red-soft), var(--vl-red-soft)), var(--vl-surface);
    gap: 12px;
    flex-wrap: wrap;
  }
  .alert-left { display: flex; align-items: center; gap: 10px; font-size: 13px; }
  .alert-left span { display: block; font-size: 12px; color: var(--vl-text-muted); }
  .alert-chips { display: flex; flex-wrap: wrap; gap: 8px; }

  .page { display: flex; flex-direction: column; gap: 16px; }
  .page-head { display: flex; align-items: center; justify-content: space-between; }
  .page-head h1 { margin: 0; font-size: 24px; }
  .page-head p { margin: 3px 0 0; font-size: 13px; color: var(--vl-text-muted); }

  .layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 340px;
    gap: 14px;
    align-items: start;
  }
  .main-col, .side-col { display: flex; flex-direction: column; gap: 14px; min-width: 0; }

  .hosts-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; }

  .host-panel { padding: 16px; border-radius: 10px; display: flex; flex-direction: column; gap: 12px; }
  .host-top { display: flex; align-items: center; justify-content: space-between; }
  .host-id { display: flex; align-items: center; gap: 10px; }
  .host-title { font-size: 15px; font-weight: 700; }
  .host-sub, .host-ip { font-size: 12px; color: var(--vl-text-muted); }

  .metrics-row { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
  .metric-box span { font-size: 12px; color: var(--vl-text-muted); }
  .metric-box strong { display: block; font-size: 22px; margin: 2px 0 2px; }
  .metric-box strong.warn { color: var(--vl-red); }
  .metric-box small { display: block; font-size: 11px; color: var(--vl-text-dim); margin-bottom: 6px; }
  .bar { height: 4px; border-radius: 99px; background: var(--vl-border); overflow: hidden; }
  .fill { height: 100%; background: var(--vl-accent); }
  .fill.warn { background: var(--vl-red); }

  .hw-row {
    display: flex; flex-wrap: wrap; align-items: center; gap: 16px;
    font-size: 12px; color: var(--vl-text-muted);
    padding-top: 10px; border-top: 1px solid var(--vl-border);
  }
  .hw-row strong { color: inherit; font-weight: 600; }
  .hw-btn { display: inline-flex; align-items: center; gap: 5px; padding: 0; border: 0; background: none; color: inherit; font: inherit; cursor: pointer; }
  .hw-btn:hover { text-decoration: underline; }

  .ops-bottom { display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr); gap: 14px; }
  .panel { padding: 16px; border-radius: 10px; min-width: 0; }
  .panel-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; gap: 8px; }
  .panel-head h3 { margin: 0; font-size: 15px; display: inline-flex; align-items: center; gap: 7px; }
  .panel-head span { font-size: 12px; color: var(--vl-text-muted); }
  .count { font-size: 12px; padding: 0 7px; border-radius: 99px; background: var(--vl-red-soft); color: var(--vl-red); }

  .legend { display: flex; gap: 14px; font-size: 12px; color: var(--vl-text-muted); margin-bottom: 8px; }
  .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }
  .dot.rx, .line.rx { stroke: var(--vl-accent); background: var(--vl-accent); }
  .dot.tx, .line.tx { stroke: var(--vl-text-dim); background: var(--vl-text-dim); }
  .chart { width: 100%; height: 150px; border-radius: 10px; background: var(--vl-inset); }
  .line { fill: none; stroke-width: 2; vector-effect: non-scaling-stroke; }

  .host-bars { margin-bottom: 12px; }
  .host-bar-row { display: grid; grid-template-columns: 110px 1fr 70px; align-items: center; gap: 10px; font-size: 13px; }
  .hb-track { height: 10px; border-radius: 99px; background: var(--vl-border); overflow: hidden; }
  .hb-fill { height: 100%; background: var(--vl-accent); }
  .hb-count { text-align: right; color: var(--vl-text-muted); }

  .c-icon { flex: none; display: grid; place-items: center; width: 38px; height: 38px; border-radius: 10px; background: var(--vl-surface-hover); }
  .c-who { flex: 1; min-width: 0; text-align: left; }
  .deploy-list { display: flex; flex-direction: column; gap: 10px; }
  .deploy-item { display: flex; align-items: center; justify-content: space-between; font-size: 13px; }
  .deploy-item > div { min-width: 0; flex: 1; overflow-wrap: break-word; word-break: normal; }
  .op-search { margin: 8px 0; }
  .undo-bar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 13px; }
  .accessory-row { opacity: .92; }
  :global(.collapsible .head) .op-search { margin: 0; max-width: 220px; }
  .open-app { width: 100%; border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .open-app:hover { background: var(--vl-surface-hover); }
  .deploy-row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 10px; }
  .deploy-row > .open-app { flex: 1 1 200px; min-width: 0; }
  .deploy-row > :global(.shortcuts) { flex: 1 1 100%; justify-content: flex-start; }
  .side-item { font-size: 13px; }
  .d-host { font-size: 12px; color: var(--vl-text-dim); }

  .backup-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  .backup-grid span.b-label { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--vl-text-muted); }
  .backup-grid strong { display: block; font-size: 15px; margin: 4px 0 2px; }
  .backup-grid small { font-size: 11px; color: var(--vl-text-dim); overflow-wrap: anywhere; }
  .backup-actions { margin-top: 12px; display: flex; flex-direction: column; gap: 6px; }
  .restore-note { font-size: 11px; color: var(--vl-text-dim); }
  .restore-form { display: flex; flex-direction: column; gap: 8px; }
  .restore-form input { padding: 8px 10px; border-radius: 8px; border: 1px solid var(--vl-border); background: var(--vl-inset); color: inherit; font: inherit; }
  .restore-buttons { display: flex; gap: 8px; }
  .restore-msg { color: var(--vl-red); }
  .hw-fan { display: inline-flex; align-items: center; gap: 5px; }

  @media (max-width: 1100px) {
    .layout { grid-template-columns: minmax(0, 1fr); }
    .ops-bottom { grid-template-columns: minmax(0, 1fr); }
  }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .ops-bottom, :global(.mobile-shell) .layout { grid-template-columns: minmax(0, 1fr); }
  :global(.mobile-shell) .metrics-row { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  :global(.mobile-shell) .deploy-item > div { min-width: 0; overflow-wrap: anywhere; }
  :global(.mobile-shell) .panel-head { flex-wrap: wrap; gap: 2px 12px; }
</style>
