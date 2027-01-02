<script>
  // Resumo do app: endereço, imagem, cada container e, para o que veio do Git, a remoção.
  import { readable } from 'svelte/store';
  import { ExternalLink } from 'lucide-svelte';
  import { containerState, iconSlug, shortImage, STATES, statusLabel } from '../../lib/apps.js';
  import SelfhIcon from '../../template/components/SelfhIcon.svelte';
  import DataWarning from '../DataWarning.svelte';
  import AddressCheck from '../AddressCheck.svelte';
  import RouteForm from './RouteForm.svelte';
  import RemoveApp from '../RemoveApp.svelte';
  import RemoveShortcut from './RemoveShortcut.svelte';
  import DriftSection from './DriftSection.svelte';
  import ProblemCard from './ProblemCard.svelte';
  import RecreateButton from './RecreateButton.svelte';
  import AppUsage from './AppUsage.svelte';
  import ContainerActions from './ContainerActions.svelte';
  import { apps, appGitops, containers } from '../../lib/live.js';
  import { openContainerApp } from '../../lib/open-app.js';
  import { apiPost } from '../../lib/api.js';
  import { t } from '../../lib/i18n.js';
  export let app;
  export let isAdmin = false;

  let removed = '';
  $: inGit = $apps.data?.apps.some((a) => a.name === app.id && a.source === 'git');
  $: detail = inGit ? appGitops(app.id) : readable({ data: null });
  $: warning = $detail.data?.data_warning;

  function onRemoved(r) {
    removed = r.message;
    apps.refresh();
    containers.refresh();
  }

  $: running = app.containers.filter((c) => c.status === 'running').length;
  let editingDesc = false, descDraft = '', descMsg = '';
  async function saveDesc() {
    const target = app.main?.name || app.containers[0]?.name;
    if (!target) return;
    try {
      await apiPost(`/api/containers/${encodeURIComponent(target)}/description`, { description: descDraft.trim() }, 'PUT');
      editingDesc = false; descMsg = '';
      containers.refresh();
    } catch (e) { descMsg = e.message; }
  }
</script>

{#if app.state !== 'stopped' && app.containers.length}<AppUsage {app} />{/if}
{#if app.containers.length}
  <section class="desc">
    <h3>{$t('app.description')}</h3>
    {#if editingDesc}
      <textarea bind:value={descDraft} maxlength="500" rows="3" placeholder={$t('app.description.placeholder')}></textarea>
      <div class="desc-actions">
        <button type="button" class="vl-btn vl-btn-primary" on:click={saveDesc}>{$t('app.description.save')}</button>
        <button type="button" class="vl-btn" on:click={() => (editingDesc = false)}>{$t('app.description.cancel')}</button>
      </div>
      {#if descMsg}<p class="desc-msg" role="status">{descMsg}</p>{/if}
    {:else if app.description}
      <p class="desc-text">{app.description}</p>
      {#if isAdmin}<button type="button" class="vl-btn" on:click={() => { descDraft = app.description_source === 'manual' ? app.description : ''; editingDesc = true; }}>{$t('app.description.edit')}</button>{/if}
    {:else}
      <p class="desc-text muted">{$t('app.description.empty')}</p>
      {#if isAdmin}<button type="button" class="vl-btn" on:click={() => { descDraft = ''; editingDesc = true; }}>{$t('app.description.add')}</button>{/if}
    {/if}
  </section>
{/if}


<dl>
  {#if app.url}<div><dt>{$t('ap.overview.address')}</dt><dd><a href={app.url} target="_blank" rel="noreferrer" on:click|preventDefault={() => openContainerApp(app, () => {}, true)}>{app.host}</a></dd></div>{/if}
  {#if app.containers.length}<div><dt>{$t('ap.overview.containers')}</dt><dd>{$t('ap.overview.runningOf').replace('{running}', running).replace('{total}', app.containers.length)}</dd></div>{/if}
  {#if app.containers.length === 1}<div><dt>{$t('ap.overview.image')}</dt><dd><code>{shortImage(app.image)}</code></dd></div>{/if}
</dl>

{#if isAdmin && inGit && running && app.url?.startsWith('https://')}{#key app.id}<AddressCheck name={app.id} url={app.url} />{/key}{/if}
{#if isAdmin && inGit && app.url?.startsWith('https://')}<RouteForm {app} />{/if}

{#if app.containers.length}
  <h3>{$t('ap.overview.containers')}</h3>
  <ul>
    {#each app.containers as c (c.name)}
      <li>
        <SelfhIcon slug={c.icon || iconSlug(c.image)} alt="" size={20} />
        <div class="who"><strong>{c.name}</strong>{#if c.accessory}<span class="acc">{$t('app.accessory')}</span>{/if}<small>{shortImage(c.image)}</small></div>
        <span class="vl-badge vl-badge-{STATES[containerState(c)].tone}">{containerState(c) === 'stopped' ? statusLabel(c.status, $t) : $t(STATES[containerState(c)].labelKey)}</span>
        {#if c.url && c.status === 'running'}<a class="open" href={c.url} target="_blank" rel="noreferrer" aria-label={$t('ap.overview.openName').replace('{name}', c.name)} title={c.url} on:click|preventDefault={() => openContainerApp({ url: c.url, name: c.name }, () => {}, true)}><ExternalLink size={16} /></a>{/if}
        {#if isAdmin && !app.platform && app.containers.length > 1}<ContainerActions container={c} />{/if}
      </li>
    {/each}
  </ul>
{:else if app.shortcut}
  <p>{$t('ap.overview.shortcutNote')}</p>
  {#if isAdmin}<RemoveShortcut {app} />{/if}
{:else}
  <p>{$t('ap.overview.traefikNote')}</p>
{/if}

{#if isAdmin && app.state === 'stopped' && app.containers.length}<ProblemCard name={app.id} />{/if}

{#if isAdmin && inGit && $detail.data?.drift?.state === 'drift'}<DriftSection app={app} drift={$detail.data.drift} runtime={$detail.data.runtime} warning={warning} />{/if}
{#if isAdmin && inGit}<div class="recriar"><RecreateButton name={app.id} /></div>{/if}

{#if removed}
  <p class="removed" role="status">{removed}</p>
{:else if inGit}
  <div class="danger">
    {#if warning}<DataWarning name={app.id} {warning} />{/if}
    <RemoveApp name={app.id} unsaved={warning?.folders} {onRemoved} />
  </div>
{/if}

<style>
  .danger, .removed, .recriar { margin-top: 22px; }
  .desc { margin: 0 0 16px; }
  .desc h3 { margin: 0 0 6px; }
  .desc-text { margin: 0 0 8px; font-size: 13px; line-height: 1.5; }
  .desc textarea { width: 100%; box-sizing: border-box; font: inherit; font-size: 16px; }
  .desc-actions { display: flex; gap: 8px; margin-top: 8px; }
  .desc-msg { color: var(--vl-red); }
  .danger { display: flex; flex-direction: column; gap: 14px; }
  dl { margin: 0; display: flex; flex-direction: column; gap: 10px; }
  dl div { display: flex; gap: 12px; font-size: 13px; }
  dt { flex: 0 0 96px; color: var(--vl-text-muted); }
  dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }
  a { color: var(--vl-accent-text); }
  h3 { margin: 22px 0 10px; font-size: 14px; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  li { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 10px; border: 1px solid var(--vl-border); border-radius: 10px; }
  .who { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; }
  .who strong { font-size: 13px; }
  .who strong, small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  small, p { font-size: 12px; color: var(--vl-text-muted); }
  .vl-badge { flex: none; }
  .open { flex: none; display: grid; place-items: center; width: 30px; height: 30px; }
  .acc { font-size: 11px; color: var(--vl-text-muted); border: 1px solid var(--vl-border); border-radius: 999px; padding: 1px 8px; }
</style>
