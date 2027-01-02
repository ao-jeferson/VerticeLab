<script>
  // Apps do celular v3: lista densa agrupada é o padrão; grade compacta
  // alterna pelo botão e a preferência fica salva neste aparelho.
  import { onMount } from 'svelte';
  import { ChevronDown, ChevronRight, LayoutGrid, List, Pin, PinOff, Plus, Search } from 'lucide-svelte';
  import { activeRoute, openAppPanel, shortcutForm } from '../store.js';
  import { installedApps, isAdmin } from '../../lib/live.js';
  import { filterApps } from '../../lib/apps.js';
  import { prefs, togglePinnedApp } from '../../lib/prefs.js';
  import { api } from '../../lib/api.js';
  import { formatBytes } from '../../lib/format.js';
  import { groupMobileApps, resolveMobileView, usageByApp, withMobileView } from '../../lib/mobile-v3.js';
  import { isPinned } from '../../lib/pinned.js';
  import { openContainerApp } from '../../lib/open-app.js';
  import { t } from '../../lib/i18n.js';
  import SelfhIcon from '../components/SelfhIcon.svelte';
  import Loading from '../../components/Loading.svelte';

  let query = '';
  let filter = 'todos';
  let usage = new Map();
  let openGroups = { pinned: true, running: true, stopped: false, accessories: false, hidden: false };

  onMount(() => {
    api('/api/metrics/apps?period=24h')
      .then((d) => { usage = usageByApp(d?.apps ?? []); })
      .catch(() => { usage = new Map(); });
  });

  $: apps = $installedApps.data ?? [];
  $: view = resolveMobileView($prefs, 'mobileAppsView');
  $: groups = groupMobileApps(apps, $prefs.hidden);
  $: main = [...groups.running, ...groups.stopped];
  $: runningCount = groups.running.length;
  $: stoppedCount = groups.stopped.length;
  $: updateCount = apps.filter((a) => a.update).length;
  $: searching = query.trim().length > 0;
  // Busca revela acessórios e escondidos; filtro segmentado vale para os principais.
  $: visible = (list) => filterApps(list, query, searching ? 'todos' : filter);
  $: pinnedApps = main.filter((a) => isPinned($prefs.pinnedApps ?? [], a.key));
  $: sections = [
    { id: 'pinned', label: $t('grid.pinned'), apps: visible(pinnedApps) },
    { id: 'running', label: $t('mobile.groupRunning'), apps: visible(groups.running) },
    { id: 'stopped', label: $t('mobile.groupStopped'), apps: visible(groups.stopped) },
    { id: 'accessories', label: $t('mobile.accessories'), hint: $t('mobile.accessoriesHint'), apps: visible(groups.accessories) },
    { id: 'hidden', label: $t('mobile.hidden'), apps: visible(groups.hidden) },
  ].filter((section) => section.apps.length || (!searching && filter === 'todos' && groups[section.id]?.length));
  $: filters = [
    ['todos', `${$t('mobile.all')} ${main.length}`],
    ['running', `${$t('mobile.groupRunning')} ${runningCount}`],
    ['stopped', `${$t('mobile.groupStopped')} ${stoppedCount}`],
    ['update', `${$t('mobile.updates')} ${updateCount}`],
  ];
  const num = (v) => (v == null ? null : Number(v).toLocaleString('pt-BR', { maximumFractionDigits: 1 }));

  function setView(next) {
    prefs.update((p) => withMobileView(p, 'mobileAppsView', next));
  }
  function open(app) {
    if (app.url && app.state !== 'stopped') openContainerApp(app, () => openAppPanel(app));
    else openAppPanel(app);
  }
  $: usageText = (app) => {
    const u = usage.get(app.id);
    if (!u || (u.cpu == null && u.memory == null)) return '';
    return [u.cpu != null ? `${num(u.cpu)}% CPU` : '', u.memory != null ? formatBytes(u.memory) : '']
      .filter(Boolean).join(' · ');
  };
</script>

<div class="mv-title-row">
  <div>
    <h1>{$t('nav.gitops')}</h1>
    <div class="mv-sub">{main.length} {$t('mobile.installed')} · {runningCount} {$t('mobile.running')} · {stoppedCount} {$t('mobile.stopped')}</div>
  </div>
  {#if $isAdmin}
    <button type="button" class="mv-action" on:click={() => shortcutForm.set(true)}><Plus size={15} /> {$t('mobile.shortcut')}</button>
  {/if}
</div>

<div class="mv-search">
  <label class="mv-searchbox">
    <Search size={17} />
    <input type="search" placeholder={$t('mobile.searchApp')} aria-label={$t('mobile.searchApp')} bind:value={query} />
  </label>
  <button type="button" class="mv-filterbtn" aria-pressed={view === 'grade'} on:click={() => setView(view === 'grade' ? 'lista' : 'grade')}>
    {#if view === 'grade'}<List size={16} /> {$t('mobile.list')}{:else}<LayoutGrid size={16} /> {$t('mobile.grid')}{/if}
  </button>
</div>

<div class="mv-seg" role="group" aria-label={$t('grid.status')}>
  {#each filters as [id, label]}
    <button type="button" class:sel={filter === id} aria-pressed={filter === id} on:click={() => { filter = id; }}>{label}</button>
  {/each}
</div>

{#if $installedApps.loading && !apps.length}
  <Loading text={$t('mobile.loadingApps')} />
{:else if !apps.length}
  <p class="mv-empty">{$installedApps.error ? `${$t('mobile.dockerUnavailable')}: ${$installedApps.error}` : $t('mobile.noApps')}</p>
{:else}
  {#each sections as section (section.id)}
    <button
      type="button" class="mv-group"
      aria-expanded={searching || openGroups[section.id]}
      on:click={() => { openGroups = { ...openGroups, [section.id]: !openGroups[section.id] }; }}
    >
      <span>{section.label}</span>
      <span class="mv-count">{section.apps.length}</span>
      {#if section.hint}<span class="hint">{section.hint}</span>{/if}
      <span class="mv-chev">{#if searching || openGroups[section.id]}<ChevronDown size={16} />{:else}<ChevronRight size={16} />{/if}</span>
    </button>
    {#if searching || openGroups[section.id]}
      {#if view === 'grade'}
        <div class="grid">
          {#each section.apps as app (app.key)}
            <button type="button" class="gapp" aria-label={`${$t('mobile.openApp')} ${app.name}`} on:click={() => open(app)}>
              <span class="gtile">
                <SelfhIcon slug={app.icon} alt="" size={32} />
                <span class="mv-dot" class:amber={app.state === 'unresponsive'} class:gray={app.state === 'stopped'}></span>
              </span>
              <span class="gname">{app.name}</span>
              <small>{usageText(app).split(' · ')[0] || app.host || ''}</small>
            </button>
          {/each}
        </div>
      {:else}
        <div class="mv-listcard">
          {#each section.apps as app (app.key)}
            <div class="row-wrap">
              <button type="button" class="mv-row main-row" aria-label={`${$t('mobile.openApp')} ${app.name}`} on:click={() => open(app)}>
                <span class="mv-tile"><SelfhIcon slug={app.icon} alt="" size={21} /></span>
                <span class="mv-grow">
                  <span class="mv-name">{app.name}</span>
                  <span class="mv-domain">{app.host || app.image || ''}</span>
                </span>
                <span class="mv-val">
                  {#if usageText(app)}<b>{usageText(app).split(' · ')[0]}</b><br />{usageText(app).split(' · ')[1] ?? ''}<br />{/if}
                  <span class="state"><span class="mv-dot" class:amber={app.state === 'unresponsive'} class:gray={app.state === 'stopped'}></span>{app.update ? $t('filter.update') : app.state === 'stopped' ? $t('mobile.groupStopped') : $t('mobile.groupRunning')}</span>
                </span>
              </button>
              <button type="button" class="details pinbtn" class:on={isPinned($prefs.pinnedApps ?? [], app.key)}
                aria-label={`${isPinned($prefs.pinnedApps ?? [], app.key) ? $t('grid.unpin') : $t('grid.pin')} ${app.name}`}
                aria-pressed={isPinned($prefs.pinnedApps ?? [], app.key)} on:click={() => togglePinnedApp(app.key)}>
                {#if isPinned($prefs.pinnedApps ?? [], app.key)}<PinOff size={16} />{:else}<Pin size={16} />{/if}
              </button>
              <button type="button" class="details" aria-label={`${$t('mobile.detailsOf')} ${app.name}`} on:click={() => openAppPanel(app)}>
                <ChevronRight size={17} />
              </button>
            </div>
          {/each}
        </div>
      {/if}
    {/if}
  {:else}
    <p class="mv-empty">{$t('grid.noMatch')}</p>
  {/each}
  <button type="button" class="git-link" on:click={() => activeRoute.set('gitops')}>{$t('mobile.versionsGit')} ›</button>
{/if}

<style>
  .hint { letter-spacing: 0; text-transform: none; font-weight: 500; }
  .row-wrap { display: flex; align-items: stretch; border-bottom: 1px solid #1a212f; }
  .row-wrap:last-child { border-bottom: 0; }
  .main-row { flex: 1; min-width: 0; border-bottom: 0; }
  .pinbtn.on { color: #6ea8fe; }
  .details { width: 44px; min-height: 57px; border: 0; background: none; color: #5b6577; display: grid; place-items: center; cursor: pointer; flex: none; }
  .mv-domain { display: block; }
  .main-row .mv-name { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .state { display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; }
  .grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px 8px; margin: 6px 0 4px; }
  .gapp { min-height: 96px; padding: 4px 0; border: 0; background: none; color: inherit; font: inherit; text-align: center; cursor: pointer; min-width: 0; }
  .gtile { width: 58px; height: 58px; border-radius: 10px; background: #1a2130; display: grid; place-items: center; margin: 0 auto; position: relative; }
  .gtile .mv-dot { position: absolute; right: -2px; bottom: -2px; border: 2px solid #0b0e14; width: 11px; height: 11px; }
  .gname { display: block; font-size: 11.5px; font-weight: 600; color: #d5dbe7; margin-top: 6px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .gapp small { display: block; font-size: 10.5px; color: #7e8aa0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .git-link { min-height: 44px; margin-top: 14px; padding: 0 2px; border: 0; background: none; color: #6ea8fe; font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; }
</style>
