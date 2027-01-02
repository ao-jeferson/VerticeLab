<script>
  // Visão do celular v3: resumo compacto, favoritos com ícone real e maior
  // consumo agora. Tudo de API real; sem leitura, vazio honesto.
  import { onMount } from 'svelte';
  import { AlertTriangle, ChevronRight, Star } from 'lucide-svelte';
  import { activeRoute, openAppPanel } from '../store.js';
  import { appUpdates, containers, installedApps, system } from '../../lib/live.js';
  import { notifications } from '../../lib/notifications.js';
  import { prefs } from '../../lib/prefs.js';
  import { api } from '../../lib/api.js';
  import { formatBytes } from '../../lib/format.js';
  import { formatUptime } from '../../lib/host.js';
  import { favoriteApps, toggleFavoriteKey, topConsumers } from '../../lib/mobile-v3.js';
  import { openContainerApp } from '../../lib/open-app.js';
  import { t } from '../../lib/i18n.js';
  import SelfhIcon from '../components/SelfhIcon.svelte';
  import Loading from '../../components/Loading.svelte';

  let metrics = null;
  let usage = null;
  let editing = false;

  onMount(() => {
    api('/api/metrics?period=24h').then((d) => { metrics = d; }).catch(() => { metrics = {}; });
    api('/api/metrics/apps?period=24h').then((d) => { usage = d; }).catch(() => { usage = {}; });
  });

  $: s = $system.data;
  $: apps = $installedApps.data ?? [];
  $: containerCount = $containers.data?.containers?.length ?? null;
  $: alerts = $notifications.filter((n) => n.level === 'alerta');
  $: updates = ($appUpdates.data?.apps ?? []).filter((u) => u.available).length;
  $: memPercent = s?.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : 0;
  $: disk = (s?.disks ?? []).find((d) => d.percent != null) ?? s?.disks?.[0] ?? null;
  $: cpuPoints = metrics?.series?.cpu?.points ?? [];
  $: bars = cpuPoints.slice(-24);
  $: peak = bars.length ? Math.max(...bars.map((p) => p[3] ?? p[1] ?? 0)) : null;
  $: favorites = favoriteApps(apps, $prefs.mobileFavorites ?? []);
  $: top = topConsumers(usage?.apps ?? [], apps, 5);
  const num = (v, d = 1) => (v == null ? '—' : Number(v).toLocaleString('pt-BR', { maximumFractionDigits: d }));

  function open(app) {
    if (editing) {
      prefs.update((p) => ({ ...p, mobileFavorites: toggleFavoriteKey(p.mobileFavorites ?? favorites.map((f) => f.key), app.key) }));
      return;
    }
    if (app.url && app.state !== 'stopped') openContainerApp(app, () => openAppPanel(app));
    else openAppPanel(app);
  }
  $: editList = editing
    ? apps.filter((a) => !a.accessory && (a.url || a.links?.length)).slice(0, 20)
    : favorites;
  $: isFav = (app) => ($prefs.mobileFavorites ?? favorites.map((f) => f.key)).includes(app.key);
</script>

<div class="mv-title-row">
  <div>
    <h1>{$t('nav.overview')}</h1>
    <div class="mv-sub">{$t('mobile.updatedNow')}{containerCount != null ? ` · ${containerCount} ${$t(containerCount === 1 ? 'mobile.containerOne' : 'mobile.containers')}` : ''} · {apps.length} {$t(apps.length === 1 ? 'mobile.appsWordOne' : 'mobile.appsWord')}</div>
  </div>
  <span class="mv-pill" class:amber={alerts.length || $system.error}>
    ● {$system.error ? $t('mobile.unavailable') : alerts.length ? $t('mobile.attention') : $t('mobile.operational')}
  </span>
</div>

{#if updates || alerts.length}
  <button type="button" class="alert" on:click={() => activeRoute.set('operacao')}>
    <AlertTriangle size={16} />
    <span>
      {#if updates}<b>{updates} {$t('mobile.updatesAvailable')}</b>{/if}
      {#if updates && alerts.length} · {/if}
      {#if alerts.length}{alerts.length} {$t('mobile.alertsOpen')}{/if}
    </span>
    <ChevronRight size={16} />
  </button>
{/if}

<section class="mv-card" aria-label={s?.hostname || 'Host'}>
  <div class="host-head">
    <b>{s?.hostname || 'Host'}</b>
    <span class="mv-sub">{s?.cpu_model ?? $t('host.noData')}{s?.uptime_seconds ? ` · ${$t('mobile.uptime')} ${formatUptime(s.uptime_seconds)}` : ''}</span>
  </div>
  {#if s}
    <div class="metrics">
      <div class="metric"><span class="metric-label">{$t('mobile.cpu')}</span><div><b>{num(s.cpu_percent_est, 0)}%</b> <small>{$t('mobile.load')} {num(s.load_1m, 2)}</small></div><div class="bar"><i style="width:{Math.min(100, s.cpu_percent_est ?? 0)}%"></i></div></div>
      <div class="metric"><span class="metric-label">{$t('mobile.memory').toUpperCase()}</span><div><b>{num(s.mem_used_gb)}</b> <small>{$t('mobile.of')} {num(s.mem_total_gb)} GB</small></div><div class="bar"><i class="blue" style="width:{memPercent}%"></i></div></div>
      <div class="metric"><span class="metric-label">{$t('mobile.disk').toUpperCase()}</span><div><b>{disk?.percent != null ? `${num(disk.percent, 0)}%` : '—'}</b> <small>{disk ? `${num(disk.used_gb)} ${$t('mobile.of')} ${num(disk.total_gb, 0)} GB` : $t('mobile.noReading')}</small></div><div class="bar"><i style="width:{disk?.percent ?? 0}%"></i></div></div>
      <div class="metric"><span class="metric-label">{$t('mobile.temperature').toUpperCase()}</span><div><b>{s.temp_c != null ? `${num(s.temp_c, 0)}°C` : '—'}</b> <small>{s.fans?.[0]?.rpm ? `${num(s.fans[0].rpm, 0)} rpm` : $t('mobile.noSensor')}</small></div><div class="bar"><i class="amber" style="width:{s.temp_c != null ? Math.min(100, s.temp_c) : 0}%"></i></div></div>
    </div>
    {#if bars.length}
      <div class="spark" aria-hidden="true">
        {#each bars as p}<i class:hot={(p[1] ?? 0) >= 80} style="height:{Math.max(6, Math.min(100, p[1] ?? 0))}%"></i>{/each}
      </div>
      <div class="mv-sub">{$t('mobile.cpu24h')}{peak != null ? ` · ${$t('mobile.peak')} ${num(peak, 0)}%` : ''}</div>
    {/if}
  {:else if $system.loading}
    <Loading text={$t('host.reading')} />
  {:else}
    <p class="mv-empty">{$t('host.noData')}{$system.error ? `: ${$system.error}` : ''}</p>
  {/if}
</section>

<div class="mv-sec">
  <span>{$t('mobile.favorites')}</span>
  <button type="button" aria-pressed={editing} on:click={() => { editing = !editing; }}>{editing ? $t('common.done') : $t('mobile.edit')}</button>
</div>
{#if editList.length}
  <div class="favs">
    {#each editList as app (app.key)}
      <button type="button" class="fav" aria-label={`${editing ? $t('mobile.favorites') : $t('mobile.openApp')} ${app.name}`} on:click={() => open(app)}>
        <span class="fav-tile">
          <SelfhIcon slug={app.icon} alt="" size={28} />
          <span class="mv-dot" class:amber={app.state === 'unresponsive'} class:gray={app.state === 'stopped'}></span>
          {#if editing && isFav(app)}<span class="fav-star"><Star size={13} fill="currentColor" /></span>{/if}
        </span>
        <span class="fav-name">{app.name}</span>
      </button>
    {/each}
  </div>
{:else}
  <p class="mv-empty">{$t('mobile.noFavorites')}</p>
{/if}

<div class="mv-sec">
  <span>{$t('mobile.topUsage')}</span>
  <button type="button" on:click={() => activeRoute.set('operacao')}>{$t('nav.ops')} ›</button>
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

<style>
  .alert { display: flex; gap: 10px; align-items: center; width: 100%; min-height: 48px; background: rgba(245,165,36,.09); border: 1px solid rgba(245,165,36,.35); border-radius: 10px; padding: 11px 13px; margin-top: 12px; font: inherit; font-size: 13px; color: inherit; text-align: left; cursor: pointer; }
  .alert span { flex: 1; min-width: 0; }
  .alert b { color: #fbbf24; }
  .host-head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; flex-wrap: wrap; }
  .host-head b { font-size: 15px; }
  .metrics { display: grid; grid-template-columns: 1fr 1fr; gap: 12px 18px; margin-top: 12px; }
  .metric-label { font-size: 10.5px; letter-spacing: .8px; color: #7e8aa0; font-weight: 700; }
  .metric b { font-size: 20px; letter-spacing: -.4px; font-variant-numeric: tabular-nums; }
  .metric small { color: #8b96a9; font-size: 11.5px; }
  .bar { height: 4px; background: #232b3b; border-radius: 4px; margin-top: 5px; overflow: hidden; }
  .bar i { display: block; height: 100%; border-radius: 4px; background: #4ade80; }
  .bar i.blue { background: #5b9dff; }
  .bar i.amber { background: #f5a524; }
  .spark { display: flex; align-items: flex-end; gap: 3px; height: 44px; margin-top: 14px; }
  .spark i { flex: 1; background: #2c4a7c; border-radius: 2px 2px 0 0; min-height: 3px; }
  .spark i.hot { background: #d93a42; }
  .favs { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; }
  .fav { min-height: 76px; padding: 4px 0; border: 0; background: none; color: inherit; font: inherit; text-align: center; cursor: pointer; min-width: 0; }
  .fav-tile { width: 52px; height: 52px; border-radius: 10px; background: #1a2130; display: grid; place-items: center; margin: 0 auto; position: relative; }
  .fav-tile .mv-dot { position: absolute; right: -2px; bottom: -2px; border: 2px solid #0b0e14; width: 11px; height: 11px; }
  .fav-star { position: absolute; top: -5px; right: -5px; color: #fbbf24; background: #0b0e14; border-radius: 50%; display: grid; place-items: center; width: 20px; height: 20px; }
  .fav-name { display: block; font-size: 11px; color: #c6cedd; margin-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .mv-domain { display: block; }
</style>
