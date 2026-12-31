<script>
  // Início do celular: host, alertas e um atalho por app. Tudo vem das APIs, sem valor de exemplo.
  import { AlertTriangle, ArrowRight, Clock, Cpu, DatabaseBackup, HardDrive, Server, MemoryStick, Thermometer } from 'lucide-svelte';
  import { activeRoute, hostDetail, openAppPanel, storeApp } from '../store.js';
  import { appBackups, installedApps, isAdmin, me, routes, system } from '../../lib/live.js';
  import { homeApps, STATES } from '../../lib/apps.js';
  import { backupSummary } from '../../lib/backup.js';
  import { formatUptime } from '../../lib/host.js';
  import { notifications } from '../../lib/notifications.js';
  import { prefs } from '../../lib/prefs.js';
  import { openContainerApp } from '../../lib/open-app.js';
  import AppSuggestions from '../../components/AppSuggestions.svelte';
  import Loading from '../../components/Loading.svelte';
  import HomeWidgets from '../components/HomeWidgets.svelte';
  import SelfhIcon from '../components/SelfhIcon.svelte';


  $: s = $system.data;
  $: memPercent = s && s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : 0;
  $: alerts = $notifications.filter((n) => n.level === 'alerta');
  $: apps = homeApps($installedApps.data ?? [], $prefs.hidden);
  $: backup = $appBackups.data ? backupSummary($appBackups.data.apps ?? []) : null;
  const today = new Date().toLocaleDateString('pt-BR', { weekday: 'short', day: 'numeric', month: 'short' });
</script>

<div class="greet">
  <h1>Início</h1>
  <span class="muted">{today}</span>
</div>
<p class="muted hello">{$me.data?.username ? `Olá, ${$me.data.username}` : ''}</p>

<section class="card vl-glass" aria-label="Servidor">
  <div class="host">
    <span class="host-icon"><Server size={22} /></span>
    <div class="host-text">
      <strong>{s?.hostname || 'Host'}</strong>
      <div class="muted">{s?.cpu_model ?? 'Sem dados do host'}</div>
    </div>
    <span class="vl-badge" class:vl-badge-green={!$system.error && !alerts.length} class:vl-badge-amber={!$system.error && alerts.length}>{$system.error ? 'indisponível' : alerts.length ? 'atenção' : 'ativo'}</span>
  </div>
  <div class="metrics">
    <div class="metric"><span><Cpu size={14} /> CPU</span><strong>{s ? `${s.cpu_percent_est ?? 0}%` : '—'}</strong><i class="bar bar-accent"><b style="width: {s ? Math.min(100, s.cpu_percent_est ?? 0) : 0}%"></b></i></div>
    <div class="metric"><span><MemoryStick size={14} /> RAM</span><strong>{s ? `${memPercent}%` : '—'}</strong><i class="bar"><b style="width: {memPercent}%"></b></i></div>
    <button type="button" class="metric" on:click={() => hostDetail.set('sensors')}><span><Thermometer size={14} /> Temp.</span><strong>{s?.temp_c != null ? `${s.temp_c}°C` : 'Ver sensores'}</strong><i class="bar bar-ok"><b style="width: {s?.temp_c != null ? Math.min(100, s.temp_c) : 0}%"></b></i></button>
  </div>
  <div class="uptime"><Clock size={12} /> Ligado {formatUptime(s?.uptime_seconds)}</div>
  <!-- Alertas moram em Operação; aqui é só uma linha que leva até lá. -->
  {#if alerts.length}
    <button type="button" class="alert-line" on:click={() => activeRoute.set('operacao')}>
      <AlertTriangle size={14} />
      <span>{alerts.length === 1 ? '1 alerta aberto' : `${alerts.length} alertas abertos`}</span>
      <ArrowRight size={14} />
    </button>
  {/if}
</section>

<HomeWidgets />

<div class="head">
  <h2>Aplicações</h2>
  <button type="button" on:click={() => activeRoute.set('apps')}>Ver e controlar <ArrowRight size={14} /></button>
</div>
{#if apps.length}
  <div class="tiles">
    {#each apps as app (app.key)}
      {@const opens = app.url && app.state !== 'stopped'}
      <svelte:element
        this={opens ? 'a' : 'button'}
        class="tile"
        href={opens ? app.url : undefined}
        target={opens ? '_blank' : undefined}
        rel={opens ? 'noreferrer' : undefined}
        type={opens ? undefined : 'button'}
        role={opens ? 'link' : 'button'}
        aria-label={`${app.name}, ${STATES[app.state].label}${app.update ? ', versão nova' : ''}`}
        on:click={(e) => { if (!opens) { openAppPanel(app); return; } e.preventDefault(); openContainerApp(app, () => openAppPanel(app)); }}
      >
        <span class="icon vl-glass">
          <SelfhIcon slug={app.icon} alt="" size={30} />
          <span class="vl-dot vl-dot-{STATES[app.state].tone}"></span>
        </span>
        <span class="name" lang="en">{app.name}</span>
      </svelte:element>
    {/each}
  </div>
{:else if $installedApps.loading}
  <Loading text="Carregando aplicações…" />
{:else}
  <p class="muted">{$installedApps.error ? `Docker indisponível: ${$installedApps.error}` : 'Nenhum app com endereço para abrir. Instale o primeiro pela Loja.'}</p>
{/if}
{#if $routes.data?.error}<p class="muted">Traefik indisponível, então os apps com domínio podem não aparecer: {$routes.data.error}</p>{/if}

{#if $isAdmin}<AppSuggestions onPick={(app) => { storeApp.set(app); activeRoute.set('loja'); }} />{/if}

<div class="summary">
  <div class="card vl-glass">
    <span class="top"><DatabaseBackup size={16} /> Backup</span>
    <strong>{backup ? backup.title : 'Sem dados'}</strong>
    {#if backup}<small>{backup.text}</small>{/if}
  </div>
  <button type="button" class="card vl-glass" on:click={() => hostDetail.set('storage')}>
    <span class="top"><HardDrive size={16} /> Armazenamento</span>
    {#each s?.disks ?? [] as d}
      <span class="disk"><small>{d.device}</small> <strong>{d.percent != null ? `${d.percent}%` : '—'}</strong></span>
    {:else}
      <strong>—</strong>
    {/each}
  </button>
</div>

<style>
  h1 { margin: 0; font-size: 28px; }
  h2 { margin: 0; font-size: 16px; }
  .muted { margin: 2px 0 0; font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .card { display: flex; flex-direction: column; gap: 10px; padding: 14px; border-radius: 16px; color: inherit; font: inherit; text-align: left; min-width: 0; }
  button { cursor: pointer; }
  .host { display: flex; align-items: center; gap: 10px; }
  .metrics { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); padding-top: 10px; border-top: 1px solid var(--vl-border); }
  .metric { display: flex; flex-direction: column; gap: 4px; min-width: 0; padding: 0 10px; border: 0; border-left: 1px solid var(--vl-border); background: none; color: inherit; font: inherit; text-align: left; }
  .metric:first-child { padding-left: 0; border-left: 0; }
  .uptime { display: flex; align-items: center; justify-content: flex-end; gap: 4px; font-size: 11px; color: var(--vl-text-muted); }
  .host { display: flex; align-items: center; gap: 12px; }
  .host-icon { display: grid; place-items: center; width: 52px; height: 52px; border-radius: 14px; background: var(--vl-inset); flex: none; }
  .host-text { flex: 1; min-width: 0; }
  .greet { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
  .hello { margin: 0; }
  .bar { display: block; height: 4px; margin-top: 4px; border-radius: 4px; background: var(--vl-border); overflow: hidden; }
  .bar b { display: block; height: 100%; background: var(--vl-text-muted); }
  .bar-accent b { background: var(--vl-accent); }
  .bar-ok b { background: var(--vl-green, #22c55e); }
  .metrics span { display: flex; align-items: center; gap: 4px; font-size: 12px; color: var(--vl-text-muted); }
  .metrics strong { font-size: 16px; font-variant-numeric: tabular-nums; }
  .alert-line { display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 2px; border: 0; background: none; color: var(--vl-red); font: inherit; font-size: 13px; text-align: left; }
  .alert-line span { flex: 1; min-width: 0; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .head button { display: inline-flex; align-items: center; gap: 4px; min-height: 44px; padding: 0; border: 0; background: none; color: var(--vl-accent-text); font: inherit; font-size: 13px; }
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(72px, 1fr)); gap: 14px 8px; }
  .tile { display: flex; flex-direction: column; align-items: center; gap: 6px; min-width: 0; padding: 0; border: 0; background: none; color: var(--vl-text); font: inherit; text-decoration: none; }
  .icon { position: relative; display: grid; place-items: center; width: 58px; height: 58px; border-radius: 16px; }
  .icon .vl-dot { position: absolute; right: 5px; bottom: 5px; }
  /* Nome inteiro: quebra em até duas linhas, sem reticências. */
  .name { max-width: 100%; font-size: 12px; line-height: 1.3; text-align: center; overflow-wrap: break-word; word-break: normal; hyphens: auto; }
  .summary { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .top { display: flex; align-items: center; gap: 6px; font-size: 13px; color: var(--vl-text-muted); }
  .summary strong { font-size: 14px; }
  small { font-size: 12px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .disk { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
  button:focus-visible, .tile:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: 2px; }
</style>
