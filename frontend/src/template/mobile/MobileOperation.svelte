<script>
  // Operação do celular v3: detalhe do host sem duplicar a Visão —
  // números completos, contêineres por CPU, alertas e ações do host.
  import { onMount } from 'svelte';
  import { AlertTriangle, ChevronRight } from 'lucide-svelte';
  import { activeRoute, hostDetail, openAppPanel, settingsSection } from '../store.js';
  import { alerts as alertStore, backups, containers, installedApps, isAdmin, network, smart, system } from '../../lib/live.js';
  import { groupAlerts } from '../../lib/alerts.js';
  import { api } from '../../lib/api.js';
  import { formatBytes } from '../../lib/format.js';
  import { topConsumers } from '../../lib/mobile-v3.js';
  import { t } from '../../lib/i18n.js';
  import SelfhIcon from '../components/SelfhIcon.svelte';
  import Loading from '../../components/Loading.svelte';

  let usage = null;
  onMount(() => {
    api('/api/metrics/apps?period=24h').then((d) => { usage = d; }).catch(() => { usage = {}; });
  });

  $: s = $system.data;
  $: list = $containers.data?.containers ?? [];
  $: running = list.filter((c) => c.status === 'running').length;
  $: alerts = groupAlerts($alertStore.data?.alerts ?? []);
  $: disk = (s?.disks ?? []).find((d) => d.percent != null) ?? s?.disks?.[0] ?? null;
  $: smartReads = ($smart.data?.disks ?? []).filter((d) => d.state === 'ok');
  $: smartOk = smartReads.length > 0 && smartReads.every((d) => d.healthy === true);
  $: top = topConsumers(usage?.apps ?? [], $installedApps.data ?? [], 8);
  $: lastBackup = ($backups.data?.backups ?? [])[0] ?? null;
  $: rates = (() => {
    const samples = $network.data?.history ?? [];
    if (samples.length < 2) return null;
    const a = samples[samples.length - 2];
    const b = samples[samples.length - 1];
    const dt = Math.max(1, b.t - a.t);
    return { rx: Math.max(0, (b.rx - a.rx) / dt), tx: Math.max(0, (b.tx - a.tx) / dt) };
  })();
  const num = (v, d = 1) => (v == null ? '—' : Number(v).toLocaleString('pt-BR', { maximumFractionDigits: d }));
  const rate = (bps) => (bps == null ? '—' : bps * 8 >= 1e6 ? `${num((bps * 8) / 1e6)} Mb/s` : `${Math.round((bps * 8) / 1e3)} kb/s`);

  function openSettings(section) {
    settingsSection.set(section);
    activeRoute.set('configuracoes');
  }
</script>

<div class="mv-title-row">
  <div>
    <h1>{$t('nav.ops')}</h1>
    <div class="mv-sub">{running} {$t('mobile.of')} {list.length} {$t('mobile.opsRunning')}</div>
  </div>
  <span class="mv-pill" class:amber={alerts.length || $system.error}>
    ● {$system.error ? $t('mobile.unavailable') : alerts.length ? $t('mobile.attention') : $t('mobile.operational')}
  </span>
</div>

<section class="mv-card" aria-label={s?.hostname || 'Host'}>
  {#if s}
    <div class="kv"><span>{$t('mobile.cpu')}</span><b>{num(s.cpu_percent_est)}% · {$t('mobile.load')} {num(s.load_1m, 2)}</b></div>
    <div class="kv"><span>{$t('mobile.memory')}</span><b>{num(s.mem_used_gb)} {$t('mobile.of')} {num(s.mem_total_gb)} GB</b></div>
    <button type="button" class="kv action" on:click={() => hostDetail.set('storage')}>
      <span>{$t('mobile.disk')}</span>
      <b>{disk ? `${num(disk.used_gb)} ${$t('mobile.of')} ${num(disk.total_gb, 0)} GB` : $t('mobile.noReading')}{smartOk ? ` · ${$t('mobile.smartOk')}` : ''}</b>
      <ChevronRight size={15} />
    </button>
    <button type="button" class="kv action" on:click={() => hostDetail.set('sensors')}>
      <span>{$t('mobile.temperature')}</span>
      <b>{s.temp_c != null ? `${num(s.temp_c, 0)}°C` : $t('mobile.noSensor')}{s.fans?.[0]?.rpm ? ` · ${num(s.fans[0].rpm, 0)} rpm` : ''}</b>
      <ChevronRight size={15} />
    </button>
    <div class="kv"><span>{$t('mobile.network')}</span><b>{rates ? `↓ ${rate(rates.rx)} · ↑ ${rate(rates.tx)}` : $t('mobile.noReading')}</b></div>
  {:else if $system.loading}
    <Loading text={$t('host.reading')} />
  {:else}
    <p class="mv-empty">{$t('host.noData')}{$system.error ? `: ${$system.error}` : ''}</p>
  {/if}
</section>

{#if alerts.length}
  <div class="mv-sec"><span>{$t('mobile.alerts')}</span><span class="mv-count">{alerts.length}</span></div>
  <div class="mv-listcard">
    {#each alerts as a (a.subject)}
      <div class="mv-row static">
        <AlertTriangle size={16} />
        <span class="mv-grow"><span class="mv-name small">{a.text}{a.count > 1 ? ` ×${a.count}` : ''}</span></span>
      </div>
    {/each}
  </div>
{/if}

<div class="mv-sec">
  <span>{$t('mobile.byCpu')}</span>
  <button type="button" on:click={() => activeRoute.set('gitops')}>{$t('mobile.allContainers')} {list.length} ›</button>
</div>
{#if top.length}
  <div class="mv-listcard">
    {#each top as { row, app } (row.app)}
      <button type="button" class="mv-row" disabled={!app} on:click={() => app && openAppPanel(app, 'graficos')}>
        <span class="mv-tile"><SelfhIcon slug={app?.icon || row.app} alt="" size={21} /></span>
        <span class="mv-grow">
          <span class="mv-name">{app?.name || row.app}</span>
          <span class="mv-domain">{app?.host || ''}</span>
        </span>
        <span class="mv-val"><b>{num(row.cpu?.avg)}% CPU</b><br />{formatBytes(row.memory?.avg)}</span>
        <ChevronRight size={16} />
      </button>
    {/each}
  </div>
{:else}
  <p class="mv-empty">{$t('mobile.noUsage')}</p>
{/if}

<div class="mv-sec"><span>{$t('mobile.hostActions')}</span></div>
<div class="mv-listcard">
  {#if $isAdmin}
    <button type="button" class="mv-row" on:click={() => openSettings('armazenamento')}>
      <span class="mv-grow"><span class="mv-name small">{$t('mobile.cleanup')}</span></span>
      <ChevronRight size={16} />
    </button>
    <button type="button" class="mv-row" on:click={() => openSettings('servidor')}>
      <span class="mv-grow"><span class="mv-name small">{$t('mobile.terminalHost')}</span></span>
      <span class="mv-val">{$t('mobile.viaTailnet')}</span>
      <ChevronRight size={16} />
    </button>
    <button type="button" class="mv-row" on:click={() => openSettings('backup')}>
      <span class="mv-grow"><span class="mv-name small">{$t('mobile.panelBackup')}</span></span>
      <span class="mv-val">{lastBackup ? `${$t('mobile.lastBackup')} ${lastBackup.created ?? ''}` : $t('mobile.noBackup')}</span>
      <ChevronRight size={16} />
    </button>
  {:else}
    <div class="mv-row static"><span class="mv-grow"><span class="mv-name small">{$t('mobile.noBackup')}</span></span></div>
  {/if}
</div>

<style>
  .kv { display: flex; justify-content: space-between; align-items: center; gap: 10px; width: 100%; min-height: 44px; font-size: 13px; padding: 8px 2px; border: 0; border-bottom: 1px solid #1a212f; background: none; color: #aeb8c8; font: inherit; text-align: left; }
  .kv:last-child { border-bottom: 0; }
  .kv b { color: #e8ecf3; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; }
  .kv.action { cursor: pointer; }
  .kv.action b { margin-left: auto; }
  .mv-name.small { font-size: 14px; }
  .mv-domain { display: block; }
  .mv-row.static { cursor: default; }
</style>
