<script>
  import {
    Bell, Laptop, Cpu, MemoryStick, Thermometer, AlertTriangle, ChevronRight, ChevronLeft,
    MoreHorizontal, Home, LayoutGrid, ShoppingBag, Database, HardDrive, GitBranch, GitCommit,
    Rocket, HeartPulse, Globe, Monitor, Clock,
  } from 'lucide-svelte';
  import { readable } from 'svelte/store';
  import StoreView from '../views/StoreView.svelte';
  import AppearanceView from '../views/AppearanceView.svelte';
  import { mobileTab, storeApp, themeState, hostDetail } from '../store.js';
  import { system, routes, apps, backups, me, appGitops } from '../../lib/live.js';
  import { formatUptime, fullVolumes } from '../../lib/host.js';
  import { formatWhen } from '../../lib/versions.js';
  import { PLATFORM_PROJECT, appChoices } from '../../lib/stacks.js';
  import AppVersions from '../../components/AppVersions.svelte';
  import DataWarning from '../../components/DataWarning.svelte';
  import RemoveApp from '../../components/RemoveApp.svelte';
  import Loading from '../../components/Loading.svelte';
  import AppSuggestions from '../../components/AppSuggestions.svelte';

  // Tudo vem de APIs reais. Nenhum valor de exemplo.
  let chosenApp = null;
  $: firstApp = appChoices($apps.data?.apps ?? []).first;
  $: selectedApp = chosenApp ?? (firstApp === PLATFORM_PROJECT ? null : firstApp);
  $: detail = selectedApp ? appGitops(selectedApp) : readable({ data: null, error: null, loading: false });
  $: d = $detail.data;

  $: s = $system.data;
  $: memPercent = s && s.mem_total_gb ? Math.round((100 * s.mem_used_gb) / s.mem_total_gb) : 0;
  $: services = ($routes.data?.routes ?? []).map((r) => ({ name: r.name, sub: r.host, ok: r.ok }));
  $: alerts = [
    ...fullVolumes(s?.disks, 85).map((v) => `Disco ${v.device} (${v.mount}) ${v.percent}% usado`),
    ...(memPercent > 90 ? [`Memória ${memPercent}% usada`] : []),
    ...(d?.drift?.state === 'drift' ? [`Drift em ${selectedApp}: o estado difere do Git`] : []),
  ];
  $: lastBackup = $backups.data?.backups?.[0] ?? null;
  $: tabs = [
    { id: 'inicio', label: 'Início', icon: Home },
    { id: 'apps', label: 'Apps', icon: LayoutGrid },
    { id: 'loja', label: 'Loja', icon: ShoppingBag },
    { id: 'alertas', label: 'Alertas', icon: Bell, badge: alerts.length },
    { id: 'mais', label: 'Mais', icon: MoreHorizontal },
  ];
  $: greeting = new Date().toLocaleDateString('pt-BR', { weekday: 'short', day: 'numeric', month: 'short' });

  function openApp(name) {
    chosenApp = name;
    mobileTab.set('apps');
  }

  function exitMobilePreview() {
    themeState.update((s) => ({ ...s, mobilePreview: false }));
  }
  let removedMsg = '', removedTone = 'ok';
  async function onRemoved(r) {
    removedMsg = r.message;
    removedTone = r.status === 'ok' ? 'ok' : 'warn';
    await apps.refresh();
    chosenApp = null;
  }
</script>

<div class="mobile-shell">
  {#if $mobileTab === 'apps'}
    <header class="m-header">
      <button class="m-icon-btn" on:click={() => mobileTab.set('inicio')}>
        <ChevronLeft size={18} />
      </button>
      <div class="m-brand-center">
        <strong>VerticeLab</strong>
        <span>GITOPS</span>
      </div>
      <button class="m-icon-btn" on:click={exitMobilePreview} title="Voltar ao Desktop">
        <Monitor size={16} />
      </button>
    </header>

    <main class="m-content">
      {#if removedMsg}<p class="removed {removedTone}" role="status">{removedMsg}</p>{/if}
      {#if selectedApp}
        <div class="m-card vl-glass">
          <div class="m-app-head">
            <div>
              <div class="m-app-title">{selectedApp}</div>
              {#if d?.runtime}
                <span class="vl-badge" class:vl-badge-green={d.runtime.status === 'running'}>{d.runtime.status}</span>
              {:else}
                <span class="vl-badge">não está rodando</span>
              {/if}
            </div>
          </div>
          <div class="m-domain">{d?.runtime?.url || d?.git?.app_path || ''}</div>

          <div class="m-kv-list">
            <div class="m-kv">
              <span><GitCommit size={15} /> Commit</span>
              <strong>{d?.git?.last_commit?.hash ?? '—'}</strong>
            </div>
            <div class="m-kv">
              <span><GitBranch size={15} /> Branch</span>
              <strong>{d?.git?.branch ?? '—'}</strong>
            </div>
            <div class="m-kv">
              <span><Rocket size={15} /> Último deploy</span>
              <strong>{d?.last_deploy ? formatWhen(d.last_deploy.time) : '—'}</strong>
            </div>
            <div class="m-kv">
              <span><HeartPulse size={15} /> Drift</span>
              <strong>{d?.drift?.state === 'deploying' ? 'atualizando' : d?.drift?.state ?? '—'}</strong>
            </div>
          </div>
        </div>

        {#if d?.data_warning}<DataWarning name={selectedApp} warning={d.data_warning} />{/if}

        {#key selectedApp}<AppVersions name={selectedApp} />{/key}
        {#if $apps.data?.apps.find((a) => a.name === selectedApp)?.source === 'git'}{#key selectedApp}<RemoveApp name={selectedApp} unsaved={d?.data_warning?.folders} {onRemoved} />{/key}{/if}

        <div class="m-card vl-glass">
          <div class="m-sec-head"><strong>Linha do tempo</strong></div>
          <div class="m-tl">
            {#each d?.timeline?.commits ?? [] as c}
              <div class="m-tl-row">
                <span class="vl-dot vl-dot-green"></span>
                <div><strong>{c.message}</strong> · {c.hash}</div>
                <time>{formatWhen(c.date)}</time>
              </div>
            {:else}
              <div class="m-tl-row"><span>Sem commits para este app.</span></div>
            {/each}
          </div>
        </div>
      {:else}
        <div class="m-card vl-glass">{#if $apps.loading}<Loading text="Carregando apps…" />{:else}<p>Nenhum app encontrado.</p>{/if}</div>
      {/if}
    </main>
  {:else}
    <header class="m-header">
      <div class="m-brand">
        <div class="m-logo">V</div>
        <div>
          <div class="m-title">VerticeLab</div>
          <div class="m-sub">Painel da sua homelab</div>
        </div>
      </div>
      <div class="m-head-btns">
        <button class="m-icon-btn" on:click={exitMobilePreview} title="Voltar ao Desktop">
          <Monitor size={16} />
        </button>
        <button class="m-icon-btn"><Bell size={16} /></button>
      </div>
    </header>

    <main class="m-content">
      {#if $mobileTab === 'loja'}
      <StoreView onOpenApps={openApp} />
      {:else if $mobileTab === 'mais'}
      <AppearanceView />
      {:else}
      <div class="m-greet">
        <h1>Início</h1>
        <p>{$me.data?.username ? `Olá, ${$me.data.username} · ` : ''}{greeting}</p>
      </div>

      <div class="m-card vl-glass">
        <div class="m-host-head">
          <Laptop size={18} />
          <div>
            <strong>{s?.hostname || 'Host'}</strong>
            <span class="vl-badge" class:vl-badge-green={!$system.error}>{$system.error ? 'indisponível' : 'ativo'}</span>
            <div class="m-host-sub">{s?.cpu_model ?? 'Sem dados do host'}</div>
          </div>
          <ChevronRight size={16} />
        </div>
        <div class="m-host-metrics">
          <div><span><Cpu size={13} /> CPU</span><strong>{s ? `${s.cpu_percent_est ?? 0}%` : '—'}</strong></div>
          <div><span><MemoryStick size={13} /> RAM</span><strong>{s ? `${memPercent}%` : '—'}</strong></div>
          <button type="button" on:click={() => hostDetail.set('sensors')}><span><Thermometer size={13} /> Temp.</span><strong>{s && s.temp_c != null ? `${s.temp_c}°C` : '—'}</strong></button>
          <div><span><Clock size={13} /> Ligado</span><strong>{formatUptime(s?.uptime_seconds)}</strong></div>
        </div>
      </div>

      {#each alerts as a}
        <div class="m-alert vl-glass">
          <AlertTriangle size={18} color="var(--vl-red)" />
          <div class="m-alert-text">
            <strong>Atenção</strong>
            <span>{a}</span>
          </div>
        </div>
      {/each}

      <div class="m-sec-head">
        <strong>Serviços</strong>
        <span on:click={() => mobileTab.set('apps')}>Ver todos &gt;</span>
      </div>

      <div class="m-services-grid">
        {#each services as srv}
          <button class="m-srv-card vl-glass" on:click={() => openApp(srv.name)}>
            <div class="m-srv-icon" style="background: var(--vl-blue-soft); color: var(--vl-blue)">
              <svelte:component this={Globe} size={22} />
            </div>
            <div class="m-srv-name">{srv.name}</div>
            <div class="m-srv-sub">{srv.sub}</div>
            <div class="m-srv-on">
              <span class="vl-dot {srv.ok ? 'vl-dot-green' : 'vl-dot-red'}"></span> {srv.ok ? 'Online' : 'Indisponível'}
            </div>
          </button>
        {:else}
          {#if $routes.loading}<Loading text="Carregando aplicações…" />{:else}<p class="muted">{$routes.data?.error ? `Traefik indisponível: ${$routes.data.error}` : 'Nenhuma aplicação publicada pelo Traefik.'}</p>{/if}
        {/each}
      </div>

      {#if $mobileTab === 'inicio'}
        <AppSuggestions onPick={(app) => { storeApp.set(app); mobileTab.set('loja'); }} />
      {/if}

      <div class="m-sec-head">
        <strong>Resumo</strong>
      </div>

      <div class="m-summary-grid">
        <div class="m-card vl-glass">
          <div class="m-sum-top"><Database size={15} /> <span>Backup</span></div>
          <strong>{lastBackup ? lastBackup.created : 'Nenhum backup'}</strong>
          <small>{lastBackup ? lastBackup.name : 'Crie um backup pela tela de Operação'}</small>
        </div>
        <button type="button" class="m-card vl-glass m-storage" on:click={() => hostDetail.set('storage')}>
          <span class="m-sum-top"><HardDrive size={15} /> <span>Armazenamento</span></span>
          {#each s?.disks ?? [] as d}
            <span class="m-disk"><small>{d.device}</small> <strong>{d.percent != null ? `${d.percent}%` : '—'}</strong></span>
          {:else}
            <strong>—</strong>
          {/each}
        </button>
      </div>
      {/if}
    </main>
  {/if}

  <nav class="m-bottom-nav vl-glass">
    {#each tabs as tab}
      <button
        class="m-tab"
        class:active={$mobileTab === tab.id}
        on:click={() => mobileTab.set(tab.id)}
      >
        <svelte:component this={tab.icon} size={18} />
        <span>{tab.label}</span>
      </button>
    {/each}
  </nav>
</div>

<style>
  .m-storage { color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .m-disk { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }

  .mobile-shell {
    max-width: 430px;
    margin: 0 auto;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    padding: 12px 14px 82px;
    gap: 12px;
  }

  .m-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 4px 0;
  }

  .m-brand {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .m-logo {
    width: 32px;
    height: 32px;
    border-radius: 9px;
    background: var(--vl-accent);
    color: var(--vl-on-accent);
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .m-title {
    font-weight: 700;
    font-size: 16px;
  }

  .m-sub {
    font-size: 11px;
    color: var(--vl-text-muted);
  }

  .m-brand-center {
    text-align: center;
  }

  .m-brand-center span {
    display: block;
    font-size: 10px;
    letter-spacing: 0.08em;
    color: var(--vl-text-dim);
  }

  .m-head-btns {
    display: flex;
    gap: 8px;
  }

  .m-icon-btn {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    border: 1px solid var(--vl-border);
    background: var(--vl-surface);
    color: var(--vl-text);
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
  }

  .m-content {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .m-greet h1 {
    margin: 0;
    font-size: 24px;
  }

  .m-greet p {
    margin: 2px 0 0;
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .m-card {
    padding: 14px;
    border-radius: 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .m-host-head {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .m-host-head > div {
    flex: 1;
  }

  .m-host-sub {
    font-size: 11.5px;
    color: var(--vl-text-muted);
  }

  .m-host-metrics {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 10px 8px;
    padding-top: 8px;
    border-top: 1px solid var(--vl-border);
  }

  .m-host-metrics button {
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }

  .m-host-metrics span {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
    color: var(--vl-text-muted);
  }

  .m-host-metrics strong {
    font-size: 16px;
  }

  .m-alert {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 12px;
    border-radius: 14px;
    border-color: rgba(239, 68, 68, 0.35);
    background: rgba(239, 68, 68, 0.08);
  }

  .m-alert-text {
    flex: 1;
    font-size: 12px;
  }

  .m-alert-text strong {
    display: block;
    color: var(--vl-red);
  }

  .m-sec-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 14px;
  }

  .m-sec-head span {
    font-size: 12px;
    color: var(--vl-accent-text);
    cursor: pointer;
  }

  .m-services-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }

  .m-srv-card {
    padding: 12px 8px;
    border-radius: 14px;
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
    color: var(--vl-text);
    cursor: pointer;
  }

  .m-srv-icon {
    width: 40px;
    height: 40px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    margin-bottom: 4px;
  }

  .m-srv-name {
    font-size: 12.5px;
    font-weight: 600;
  }

  .m-srv-sub {
    font-size: 10px;
    color: var(--vl-text-dim);
  }

  .m-srv-on {
    font-size: 10.5px;
    color: var(--vl-green);
    display: flex;
    align-items: center;
    gap: 4px;
  }

  .m-summary-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }

  .m-sum-top {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .m-summary-grid small {
    font-size: 11px;
    color: var(--vl-text-dim);
  }

  .m-app-head {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .m-app-logo {
    width: 44px;
    height: 44px;
    border-radius: 12px;
    background: var(--vl-accent-soft);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .m-app-title {
    font-size: 18px;
    font-weight: 700;
  }

  .m-domain {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .m-kv-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--vl-border);
  }

  .m-kv {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 13px;
  }

  .m-kv span {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    color: var(--vl-text-muted);
  }

  .m-tl {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .m-tl-row {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12.5px;
  }

  .m-tl-row time {
    margin-left: auto;
    font-size: 11px;
    color: var(--vl-text-dim);
  }

  .m-git-actions {
    display: flex;
    gap: 8px;
  }

  .m-git-actions .vl-btn {
    flex: 1;
    font-size: 12px;
    padding: 9px 8px;
  }

  .m-bottom-nav {
    position: fixed;
    bottom: 10px;
    left: 50%;
    transform: translateX(-50%);
    width: calc(100% - 24px);
    max-width: 406px;
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    padding: 6px 4px;
    border-radius: 18px;
    z-index: 50;
  }

  .m-tab {
    background: transparent;
    border: none;
    color: var(--vl-text-muted);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 3px;
    font-size: 10.5px;
    padding: 4px;
    cursor: pointer;
  }

  .m-tab.active {
    color: var(--vl-accent-text);
    font-weight: 600;
  }
  .removed { margin: 0; font-size: 13px; color: var(--vl-green); overflow-wrap: anywhere; }
  .removed.warn { color: var(--vl-amber); }
</style>
