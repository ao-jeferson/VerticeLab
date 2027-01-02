<script>
  import { t, locale } from '../../lib/i18n.js';
  import { GitPullRequest, FolderGit2, AlertTriangle, SlidersHorizontal, ExternalLink } from 'lucide-svelte';
  import { readable } from 'svelte/store';
  import { apps, appGitops, appBackups, containers, installedApps, isAdmin } from '../../lib/live.js';
  import { backupState } from '../../lib/backup.js';
  import SelfhIcon from '../components/SelfhIcon.svelte';
  import { PLATFORM_PROJECT, appChoices, splitPlatform } from '../../lib/stacks.js';
  import { formatWhen } from '../../lib/versions.js';
  import { activeRoute, gitopsApp, themeState } from '../store.js';
  import PlatformStack from '../../components/PlatformStack.svelte';
  import AppVersions from '../../components/AppVersions.svelte';
  import DataWarning from '../../components/DataWarning.svelte';
  import RemoveApp from '../../components/RemoveApp.svelte';
  import { STATES, appOfContainer, statusLabel } from '../../lib/apps.js';
  import { openAppPanel } from '../store.js';
  import { openContainerApp } from '../../lib/open-app.js';
  import Loading from '../../components/Loading.svelte';
  import Collapsible from '../../components/Collapsible.svelte';
  import { countBadge, searchForcesOpen } from '../../lib/collapse.js';

  let chosen = $gitopsApp;
  let query = '';
  gitopsApp.set(null);
  $: choices = appChoices($apps.data?.apps ?? []);
  $: selected = chosen;
  // O VerticeLab não é um app do repositório: aqui só mostra os containers que o formam.
  $: isPlatform = selected === PLATFORM_PROJECT;
  $: platform = splitPlatform($containers.data?.containers ?? []).stack;
  $: detail = selected && !isPlatform ? appGitops(selected) : readable({ data: null, error: null, loading: false });
  $: d = $detail.data;
  $: runtime = d?.runtime ?? null;
  $: drift = d?.drift ?? null;
  $: commits = d?.timeline?.commits ?? [];
  $: activity = d?.timeline?.activity ?? [];
  $: timeline = [
    ...activity.map((a) => ({ title: a.action, tag: '', meta: a.detail, time: formatWhen(a.time, undefined, false, $locale), ok: true })),
    ...commits.map((c) => ({ title: `Commit ${c.hash}`, tag: '', meta: `${c.message} · ${c.author}`, time: formatWhen(c.date, undefined, false, $locale), ok: true })),
  ];
  $: lastDeploy = d?.last_deploy ?? null;
  $: backupApp = ($appBackups.data?.apps ?? []).find((a) => a.app === selected) ?? null;
  $: backup = backupApp ? backupState(backupApp, $t, $locale) : null;
  // Containers do app agrupados por papel: app, banco, auxiliares e proxy.
  $: ROLES = [
    ['app', $t('apps.role.app')],
    ['banco', $t('apps.role.db')],
    ['auxiliar', $t('apps.role.aux')],
    ['proxy', $t('apps.role.proxy')],
  ];
  $: members = d?.containers ?? (runtime ? [{ ...runtime, role: 'app' }] : []);
  $: resourceGroups = ROLES.map(([role, label]) => ({ label, items: members.filter((c) => c.role === role) })).filter((g) => g.items.length);
  $: panelApp = ($installedApps.data ?? []).find((a) => a.id === selected) ?? appOfContainer($installedApps.data ?? [], selected);
  // Lista enriquecida ([C13]): ícone, estado e domínio vêm dos apps instalados;
  // "com/sem repositório" vira detalhe secundário, não a única informação.
  const runtimeOf = (name) => ($installedApps.data ?? []).find((a) => a.id === name)
    ?? appOfContainer($installedApps.data ?? [], name);
  let removedMsg = '', removedTone = 'ok';
  // Detalhe em três abas: Visão geral, Versões e Recursos. A ação perigosa fica na aba própria.
  let tab = 'visao', lastSelected = null;
  $: if (selected !== lastSelected) { lastSelected = selected; tab = 'visao'; }
  $: canRemove = !isPlatform && $apps.data?.apps?.find((a) => a.name === selected)?.source === 'git';
  $: tabs = [['visao', $t('av.git.tabOverview')], ['versoes', $t('av.git.tabVersions')], ['recursos', $t('av.git.tabResources')], ...(canRemove ? [['perigo', $t('av.git.tabDanger')]] : [])];
  async function onRemoved(r) {
    removedMsg = r.message;
    removedTone = r.status === 'ok' ? 'ok' : 'warn';
    await apps.refresh();
    chosen = null;
  }
</script>

<section class="page">
  {#if $themeState.shell === 'redesenho'}
    <span class="view-toggle" role="group" aria-label={$t('nav.gitops')}>
      <button type="button" class="vl-btn" aria-pressed="false" on:click={() => activeRoute.set('apps')}>{$t('nav.installed')}</button>
      <button type="button" class="vl-btn" aria-pressed="true">{$t('nav.containers')}</button>
    </span>
  {/if}
  {#if removedMsg}<p class="removed {removedTone}" role="status">{removedMsg}</p>{/if}
  {#if !$apps.data}
    {#if $apps.error}<p class="muted">{$t('av.git.listError').replace('{error}', $apps.error)}</p>{:else}<Loading text={$t('apps.loading')} />{/if}
  {:else if !selected}
    <div class="page-header"><div><h1>Apps</h1><p>{choices.others.length ? $t('av.git.countChoose').replace('{count}', choices.others.length) : $t('av.git.listUnavailable')}</p></div></div>
    {#if !choices.others.length && $installedApps.data?.length}
      <p class="muted" role="status">{$t('av.git.listUnread').replace('{count}', $installedApps.data.length)}</p>
    {/if}
    <input class="vl-input apps-search" type="search" placeholder={$t('av.git.searchPlaceholder')} aria-label={$t('av.git.searchLabel')} bind:value={query} />
    <Collapsible id="gitops-apps" title="Apps" badge={countBadge(choices.others.filter((a) => a.name.toLowerCase().includes(query.trim().toLowerCase())).length, choices.others.length)} forceOpen={searchForcesOpen(query)}>
    <div class="apps-list">
      {#each choices.others.filter((a) => a.name.toLowerCase().includes(query.trim().toLowerCase())) as a}
        {@const rt = runtimeOf(a.name)}
        <button type="button" class="app-row vl-glass" on:click={() => (chosen = a.name)}>
          <span class="app-row-icon">{#if rt?.icon}<SelfhIcon slug={rt.icon} alt="" size={22} />{:else}<FolderGit2 size={20} />{/if}</span>
          <span class="app-row-body">
            <strong>{a.name}</strong>
            {#if rt?.host}<span class="app-row-host">{rt.host}</span>{/if}
            <span>{$t(a.source === 'docker' ? 'av.git.noRepo' : 'av.git.withRepo')}</span>
          </span>
          {#if rt}<span class="app-row-state"><span class="vl-dot vl-dot-{STATES[rt.state]?.tone ?? 'red'}"></span>{STATES[rt.state] ? $t(STATES[rt.state].labelKey) : rt.state}</span>{/if}
        </button>
      {:else}
        <p class="muted">{$t('av.git.noneFound')}</p>
      {/each}
      {#if choices.platform && 'verticelab'.includes(query.trim().toLowerCase())}
        <button type="button" class="app-row vl-glass" on:click={() => (chosen = PLATFORM_PROJECT)}>
          <span class="app-row-icon"><FolderGit2 size={20} /></span>
          <span class="app-row-body"><strong>VerticeLab</strong><span>{$t('av.git.platform')}</span></span>
          {#if platform}<span class="app-row-state"><span class="vl-dot {platform.ok ? 'vl-dot-green' : 'vl-dot-red'}"></span>{platform.ok ? $t('status.running') : $t('apps.incomplete')}</span>{/if}
        </button>
      {/if}
    </div>
    </Collapsible>
  {:else}
    <div class="app-hero vl-glass">
      <div class="hero-left">
        <div class="hero-icon">{#if panelApp?.icon}<SelfhIcon slug={panelApp.icon} alt="" size={26} />{:else}<FolderGit2 size={24} />{/if}</div>
        <div>
          <div class="hero-title">
            <h1>{isPlatform ? 'VerticeLab' : selected}</h1>
            {#if isPlatform}
              {#if platform}<span class="vl-badge" class:vl-badge-green={platform.ok} class:vl-badge-red={!platform.ok}>{platform.ok ? $t('status.running') : $t('apps.incomplete')}</span>{/if}
            {:else if runtime}
              <span class="vl-badge {runtime.status === 'running' ? 'vl-badge-green' : ''}">{statusLabel(runtime.status, $t)}</span>
            {:else}
              <span class="vl-badge">{$t('apps.notRunning')}</span>
            {/if}
          </div>
          <p>{isPlatform ? $t('apps.platformSub') : ''}{d?.git?.app_path ?? ''}{d?.git?.branch ? ` · ${$t('av.git.branch').replace('{name}', d.git.branch)}` : ''}</p>
        </div>
      </div>
      <div class="hero-actions"><button type="button" class="vl-btn todos-apps" on:click={() => (chosen = null)}>{$t('av.git.allApps')}</button>
        {#if panelApp}<button type="button" class="vl-btn" on:click={() => openAppPanel(panelApp)}><SlidersHorizontal size={14} /> {$t('apps.control')}</button>{/if}
        <select class="vl-input" aria-label={$t('apps.role.app')} value={selected} on:change={(e) => (chosen = e.currentTarget.value)}>
          {#each choices.others as a}
            <option value={a.name}>{a.name}{a.source === 'docker' ? $t('av.git.noRepoParen') : ''}</option>
          {/each}
          {#if choices.platform}<option value={PLATFORM_PROJECT}>VerticeLab</option>{/if}
        </select>
      </div>
    </div>

    {#if isPlatform}
      <div class="panel vl-glass">
        {#if platform}<PlatformStack stack={platform} />{:else}<Loading text={$t('apps.loadingContainers')} />{/if}
      </div>
    {:else}
    <nav class="detail-tabs" aria-label={$t('av.git.sections')}>
      {#each tabs as [id, label]}
        <button type="button" class="detail-tab" class:active={tab === id} class:danger={id === 'perigo'} aria-pressed={tab === id} on:click={() => (tab = id)}>{label}</button>
      {/each}
    </nav>
    {#if tab === 'visao'}
    <div class="meta-grid">
      <div class="meta-card vl-glass">
        <div class="meta-label">{$t('av.git.state')}</div>
        <div class="meta-value">{runtime ? statusLabel(runtime.status, $t) : $t('av.status.exited')}</div>
        <div class="meta-sub">{runtime ? $t('av.git.containerName').replace('{name}', runtime.name) : $t('av.git.noContainer')}</div>
        {#if panelApp}<button type="button" class="vl-btn vl-btn-sm meta-action" on:click={() => openAppPanel(panelApp)}><SlidersHorizontal size={13} /> {$t('av.git.startStopRestart')}</button>{/if}
      </div>
      {#if runtime?.url}
        <div class="meta-card vl-glass">
          <div class="meta-label">{$t('av.git.address')}</div>
          <div class="meta-value addr">{runtime.url.replace(/^https?:\/\//, '').replace(/\./g, '.\u200B')}</div>
          <div class="meta-sub">{runtime.networks?.join(', ') || $t('av.git.noNetwork')}</div>
          <a class="vl-btn vl-btn-sm meta-action" href={runtime.url} target="_blank" rel="noopener" on:click|preventDefault={() => openContainerApp({ url: runtime.url, name: selected }, () => openAppPanel(runtime), true)}><ExternalLink size={13} /> {$t('av.git.openAddress')}</a>
        </div>
      {/if}
      <div class="meta-card vl-glass">
        <div class="meta-label">{$t('av.git.lastBackup')}</div>
        <div class="meta-value">{backup ? backup.label : $t('av.git.noData')}</div>
        <div class="meta-sub">{backup ? backup.detail : $t('av.git.backupUnread')}</div>
      </div>
      {#if lastDeploy}
        <div class="meta-card vl-glass">
          <div class="meta-label">{$t('apps.lastDeploy')}</div>
          <div class="meta-value">{formatWhen(lastDeploy.time, undefined, false, $locale)}</div>
          <div class="meta-sub">{lastDeploy.detail ?? ''}</div>
        </div>
      {/if}
      {#if runtime?.image}
        <div class="meta-card vl-glass">
          <div class="meta-label">{$t('apps.image')}</div>
          <div class="meta-value">{runtime.image}</div>
          <div class="meta-sub">{runtime.name ? $t('av.git.containerName').replace('{name}', runtime.name) : ''}</div>
        </div>
      {/if}
      {#if d?.git?.last_commit || d?.git?.branch}
          <div class="meta-card vl-glass">
            <div class="meta-label">{$t('apps.commit')}</div>
            <div class="meta-value">{d?.git?.last_commit?.hash ?? '—'}{#if d?.git?.branch} <span class="branch-tag">{d.git.branch}</span>{/if}</div>
            <div class="meta-sub">{[d?.git?.last_commit?.message, d?.git?.synced ? $t('av.git.synced') : d?.git?.branch ? $t('av.git.repoNotSynced') : ''].filter(Boolean).join(' · ')}</div>
          </div>
        {/if}
        {#if drift && drift.state !== 'ok' && drift.state !== 'drift'}
          <div class="meta-card vl-glass">
            <div class="meta-label">{$t('av.git.drift')}</div>
            <div class="meta-value">{drift.state === 'deploying' ? $t('apps.updating') : drift.state}</div>
            <div class="meta-sub">{drift.reason ?? ''}</div>
          </div>
        {/if}
    </div>
    <!-- No celular, o controle do app fica no botão Controlar do topo; aqui só o endereço, para o drift subir. -->
    <div class="row-actions">
      {#if runtime?.url}<a class="vl-btn vl-btn-sm" href={runtime.url} target="_blank" rel="noopener" on:click|preventDefault={() => openContainerApp({ url: runtime.url, name: selected }, () => openAppPanel(runtime), true)}><ExternalLink size={13} /> {$t('av.git.openAddress')}</a>{/if}
    </div>

    {#if drift?.state === 'drift'}
      <div class="drift-banner vl-glass">
        <div class="drift-left">
          <AlertTriangle size={20} color="var(--vl-amber)" />
          <div>
            <div class="drift-title">{$t('apps.driftDetected')} {selected}</div>
            <div class="drift-sub">
              {#each drift.items as it}
                {it.field}: Git <b>{statusLabel(it.git, $t)}</b> {$t('apps.notRunningMark')} <b>{statusLabel(it.running, $t)}</b>.{' '}
              {/each}
              {#if $isAdmin}{$t('apps.driftHelp')}{/if}
            </div>
          </div>
        </div>
        <button type="button" class="vl-btn vl-btn-sm drift-action" on:click={() => (tab = 'versoes')}>{$t('av.git.compareArrow')}</button>
      </div>
    {/if}

    {#if d?.git?.error}
      <p class="muted">{$t('av.git.gitError').replace('{error}', d.git.error)}</p>
    {/if}

    <div class="split-grid">
      <div class="panel vl-glass">
        <Collapsible id="gitops-timeline-resumo" title={$t('apps.timeline')} badge={countBadge(Math.min(5, timeline.length), timeline.length)}>
          <button slot="actions" type="button" class="link-btn" on:click={() => (tab = 'versoes')}>{$t('av.git.fullHistory')}</button>
        <div class="timeline">
          {#each timeline.slice(0, 5) as item}
            <div class="tl-item">
              <span class="tl-dot" class:ok={item.ok}></span>
              <div class="tl-body">
                <div class="tl-top"><strong>{item.title}</strong><span class="tl-time">{item.time}</span></div>
                <div class="tl-meta">{item.meta}</div>
              </div>
            </div>
          {:else}
            <p class="muted">{$t('apps.noHistory')}</p>
          {/each}
        </div>
        </Collapsible>
      </div>
      <div class="panel vl-glass">
        <Collapsible id="gitops-recursos" title={$t('apps.resources')} badge={countBadge(members.length)} forceOpen={members.some((c) => c.status !== 'running')}>
        <div class="res-list">
          {#each resourceGroups as group}
            <h4 class="res-group">{group.label}</h4>
            {#each group.items as c}
              <div class="res-item">
                <div><div class="res-name">{c.name}</div><div class="res-desc">{c.image}</div></div>
                <span class="vl-badge {c.status === 'running' ? 'vl-badge-green' : ''}">{statusLabel(c.status, $t)}</span>
              </div>
            {/each}
          {:else}
            <p class="muted">{$t('av.git.noContainers').replace('{name}', selected)}</p>
          {/each}
        </div>
        </Collapsible>
      </div>
    </div>

    {#if d?.data_warning}<DataWarning name={selected} warning={d.data_warning} />{/if}
    {/if}

    {#if tab === 'versoes'}{#key selected}<AppVersions name={selected} />{/key}{/if}

    {#if tab === 'recursos'}
    <div class="split-grid">
      <div class="panel vl-glass">
        <Collapsible id="gitops-timeline" title={$t('apps.timeline')} badge={$t('apps.timelineSub')} defaultOpen={false}>
        <div class="timeline">
          {#each timeline as item}
            <div class="tl-item">
              <span class="tl-dot" class:ok={item.ok}></span>
              <div class="tl-body">
                <div class="tl-top">
                  <strong>{item.title}</strong>
                  <span class="tl-time">{item.time}</span>
                </div>
                <div class="tl-meta">{item.meta}</div>
              </div>
            </div>
          {:else}
            <p class="muted">{$t('apps.noHistory')}</p>
          {/each}
        </div>
        </Collapsible>
      </div>

      <div class="panel vl-glass">
        <Collapsible id="gitops-recursos-aba" title={$t('apps.resources')} badge={countBadge(members.length)} forceOpen={members.some((c) => c.status !== 'running')}>
        <div class="res-list">
          {#each resourceGroups as group}
            <h4 class="res-group">{group.label}</h4>
            {#each group.items as c}
              <div class="res-item">
                <div>
                  <div class="res-name">{c.name}</div>
                  <div class="res-desc">{c.image}</div>
                </div>
                <span class="vl-badge {c.status === 'running' ? 'vl-badge-green' : ''}">{statusLabel(c.status, $t)}</span>
              </div>
            {/each}
          {:else}
            <p class="muted">{$t('av.git.noContainers').replace('{name}', selected)}</p>
          {/each}
        </div>
        </Collapsible>
      </div>
    </div>
    {/if}
    {#if tab === 'perigo' && canRemove}
      <p class="muted">{$t('av.git.dangerHelp')}</p>
      {#key selected}<RemoveApp name={selected} unsaved={d?.data_warning?.folders} {onRemoved} />{/key}
    {/if}
    {/if}
  {/if}
</section>

<style>
  .meta-action { margin-top: 10px; display: inline-flex; align-items: center; gap: 6px; }
  .addr { overflow-wrap: anywhere; }
  .hero-actions select { min-width: 0; }
  :global(.mobile-shell) .hero-actions { width: 100%; }
  :global(.mobile-shell) .hero-actions select { display: none; }
  .hero-actions .vl-btn { white-space: nowrap; }
  .branch-tag { font-size: 12px; font-weight: 600; color: var(--vl-accent-text); margin-left: 6px; }
  .drift-action { flex: none; white-space: nowrap; }
  :global(.mobile-shell) .todos-apps { display: none; }
  /* Celular: os cartões viram uma lista só, uma linha por item (rótulo à esquerda). */
  :global(.mobile-shell) .meta-grid { grid-template-columns: minmax(0, 1fr); gap: 0; padding: 0 16px; border-radius: 10px; background: var(--vl-surface); border: 1px solid var(--vl-border); overflow: hidden; }
  :global(.mobile-shell) .meta-card { display: grid; grid-template-columns: 112px minmax(0, 1fr); column-gap: 12px; padding: 12px 0; border-radius: 0; background: none; border: 0; border-top: 1px solid var(--vl-border); }
  :global(.mobile-shell) .meta-card:first-child { border-top: 0; }
  :global(.mobile-shell) .meta-card { backdrop-filter: none; -webkit-backdrop-filter: none; box-shadow: none; }
  :global(.mobile-shell) .drift-banner { flex-direction: column; align-items: stretch; gap: 10px; }
  :global(.mobile-shell) .drift-action { align-self: flex-start; }
  :global(.mobile-shell) .meta-label { grid-column: 1; grid-row: 1 / span 4; align-self: start; font-size: 12px; }
  :global(.mobile-shell) .meta-value, :global(.mobile-shell) .meta-sub, :global(.mobile-shell) .meta-action { grid-column: 2; }
  :global(.mobile-shell) .meta-value { margin: 0; font-size: 14px; }
  :global(.mobile-shell) .meta-sub { white-space: normal; }
  :global(.mobile-shell) .meta-action { display: none; }
  .row-actions { display: none; }
  :global(.mobile-shell) .row-actions { display: flex; flex-wrap: wrap; gap: 8px; }
  /* Abas: uma fileira que rola na horizontal, com a borda cortada para indicar que há mais. */
  :global(.mobile-shell) .detail-tabs { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; mask-image: linear-gradient(90deg, #000 82%, transparent); -webkit-mask-image: linear-gradient(90deg, #000 82%, transparent); }
  :global(.mobile-shell) .detail-tabs::-webkit-scrollbar { display: none; }
  :global(.mobile-shell) .detail-tab { flex: none; }
  .detail-tabs { display: flex; gap: 6px; flex-wrap: wrap; border-bottom: 1px solid var(--vl-border, rgba(127,127,127,.25)); }
  .detail-tab { background: none; border: 0; border-bottom: 2px solid transparent; padding: 10px 12px; color: var(--vl-text-muted); font: inherit; font-size: 14px; cursor: pointer; white-space: nowrap; }
  .detail-tab.active { color: var(--vl-text); border-bottom-color: var(--vl-accent-text); font-weight: 600; }
  .link-btn { background: none; border: 0; padding: 0; color: var(--vl-accent-text); font: inherit; font-size: 13px; cursor: pointer; white-space: nowrap; }
  .detail-tab.danger.active { color: var(--vl-red); border-bottom-color: var(--vl-red); }
  .page {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .app-hero {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 16px 20px;
    border-radius: 10px;
    gap: 12px;
    flex-wrap: wrap;
  }

  .hero-left {
    display: flex;
    align-items: center;
    gap: 14px;
  }

  .hero-icon {
    width: 46px;
    height: 46px;
    border-radius: 10px;
    background: var(--vl-accent-soft);
    color: var(--vl-accent-text);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .hero-title {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .hero-title h1 {
    margin: 0;
    font-size: 20px;
    overflow-wrap: anywhere;
    min-width: 0;
  }

  .hero-left p {
    margin: 3px 0 0;
    font-size: 13px;
    color: var(--vl-text-muted);
  }

  .hero-actions {
    display: flex;
    gap: 8px;
  }

  .meta-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr));
    gap: 12px;
  }

  .meta-card {
    padding: 14px;
    border-radius: 10px;
  }

  .meta-label {
    font-size: 11px;
    font-weight: 600;
    color: var(--vl-text-dim);
    letter-spacing: 0.05em;
  }

  .meta-value {
    font-size: 15px;
    font-weight: 700;
    margin: 6px 0 3px;
    overflow-wrap: anywhere;
  }

  .meta-sub {
    font-size: 11px;
    color: var(--vl-text-muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .drift-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 14px 18px;
    border-radius: 10px;
    border-color: var(--vl-amber);
    background: linear-gradient(var(--vl-amber-soft), var(--vl-amber-soft)), var(--vl-surface);
    gap: 12px;
  }

  .drift-left {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .drift-title {
    font-size: 14px;
    font-weight: 600;
    color: var(--vl-amber);
  }

  .drift-sub {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .split-grid {
    display: grid;
    grid-template-columns: 1.4fr 1fr;
    gap: 14px;
  }

  .panel {
    padding: 16px;
    border-radius: 10px;
  }

  .panel-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 14px;
  }

  .panel-head h3 {
    margin: 0;
    font-size: 15px;
  }

  .panel-meta {
    font-size: 12px;
    color: var(--vl-text-dim);
  }

  .timeline {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .tl-item {
    display: flex;
    gap: 12px;
  }

  .tl-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--vl-text-dim);
    margin-top: 5px;
    flex-shrink: 0;
  }

  .tl-dot.ok {
    background: var(--vl-green);
  }

  .tl-body {
    flex: 1;
    min-width: 0;
  }

  .tl-top {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 14px;
  }

  .tl-time {
    margin-left: auto;
    font-size: 12px;
    color: var(--vl-text-dim);
  }

  .tl-meta {
    font-size: 12px;
    color: var(--vl-text-muted);
    margin-top: 2px;
  }

  .res-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .res-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 10px;
    border-radius: 10px;
    background: var(--vl-inset);
    border: 1px solid var(--vl-border);
  }

  .res-group {
    margin: 6px 0 0;
    font-size: 12px;
    font-weight: 600;
    color: var(--vl-text-muted);
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }

  .res-group:first-child {
    margin-top: 0;
  }

  .res-name {
    font-size: 13px;
    font-weight: 600;
  }

  .res-desc {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  @media (max-width: 1200px) {
    .split-grid { grid-template-columns: 1fr; }
  }
  .removed { margin: 0; font-size: 13px; color: var(--vl-green); overflow-wrap: anywhere; }
  .removed.warn { color: var(--vl-amber); }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .meta-value { font-size: 14px; overflow-wrap: anywhere; }
  :global(.mobile-shell) .meta-sub { white-space: normal; overflow-wrap: anywhere; }
  :global(.mobile-shell) .split-grid { grid-template-columns: minmax(0, 1fr); }
  :global(.mobile-shell) .hero-left > div:last-child, :global(.mobile-shell) .tl-body { min-width: 0; }
  :global(.mobile-shell) .drift-sub, :global(.mobile-shell) .hero-left p, :global(.mobile-shell) .res-desc { overflow-wrap: anywhere; }
  :global(.mobile-shell) .hero-actions { width: 100%; }
  :global(.mobile-shell) .hero-actions select { flex: 1; min-width: 0; }
  :global(.mobile-shell) .panel-head { flex-wrap: wrap; gap: 2px 12px; }
  .apps-search { max-width: 360px; }
  .apps-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr)); gap: 12px; }
  .app-row { display: flex; align-items: center; gap: 12px; padding: 14px; border-radius: 10px; color: inherit; font: inherit; text-align: left; cursor: pointer; min-width: 0; }
  .app-row strong { overflow-wrap: anywhere; }
  .app-row span { font-size: 12px; color: var(--vl-text-muted); }
  .app-row-icon { flex: none; width: 40px; height: 40px; border-radius: 10px; background: var(--vl-accent-soft); color: var(--vl-accent-text); display: flex; align-items: center; justify-content: center; }
  .app-row-body { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .app-row-host { overflow-wrap: anywhere; }
  .app-row-state { flex: none; display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
  .view-toggle { display: inline-flex; gap: 4px; padding: 3px; border: 1px solid var(--vl-border); border-radius: 10px; align-self: flex-start; }
  .view-toggle .vl-btn[aria-pressed='true'] { background: var(--vl-accent-soft); color: var(--vl-text); font-weight: 700; }
</style>
