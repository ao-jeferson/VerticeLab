<script>
  // Backup dos dados de um app: situação, agenda, pastas, cópias guardadas e restauração.
  import { onDestroy, onMount } from 'svelte';
  import { t, locale } from '../../lib/i18n.js';
  import { DatabaseBackup } from 'lucide-svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { appBackups, containers } from '../../lib/live.js';
  import { backupState, formatSize, FREQUENCIES, isOtherVersion, othersPaused, reasonLabel } from '../../lib/backup.js';
  import { formatWhen } from '../../lib/versions.js';
  import Loading from '../Loading.svelte';
  import Progress from '../Progress.svelte';
  import PasswordDialog from '../PasswordDialog.svelte';
  export let app;

  const base = `/api/app-backups/apps/${encodeURIComponent(app.id)}`;
  let data = null, sizes = {}, error = '', actionError = '';
  let restoring = null, withVersion = false, busy = false, restoreError = '';
  let timer, alive = true, top;
  onDestroy(() => { alive = false; clearTimeout(timer); });

  $: job = data?.job?.app === data?.app ? data?.job : null;
  $: waiting = Boolean(job) || data?.queue?.includes(data.app);
  $: state = data && backupState(data, $t, $locale);
  $: when = (iso) => formatWhen(iso, undefined, false, $locale);
  $: jobKind = job ? $t(job.kind === 'restore' ? 'ap.common.jobRestore' : job.kind === 'update' ? 'ap.common.jobUpdate' : 'ap.common.jobBackup') : '';
  $: recent = data?.restored && Date.now() - Date.parse(data.restored.at) < 24 * 3600 * 1000;
  $: others = data ? othersPaused(data) : [];

  async function load() {
    try { data = await api(base); error = ''; }
    catch (e) { error = e.status === 404 ? $t('ap.backup.notFound') : $t('ap.backup.readError'); }
    follow();
  }

  // Durante a operação só o andamento é consultado. Ao terminar, lê tudo de novo.
  function follow() {
    clearTimeout(timer);
    if (!alive || !data?.job && !data?.queue?.length) return;
    timer = setTimeout(async () => {
      const before = waiting;
      try { data = { ...data, ...await api('/api/app-backups/status') }; } catch { /* tenta de novo no próximo ciclo */ }
      if (before && data.job?.app !== data.app && !data.queue.includes(data.app)) {
        appBackups.refresh();
        containers.refresh();
        return load();
      }
      follow();
    }, 2000);
  }

  async function act(fn) {
    busy = true; actionError = '';
    try { await fn(); await load(); appBackups.refresh(); }
    catch (e) { actionError = e.message; }
    busy = false;
  }

  const run = () => act(() => apiPost(`${base}/run`, {}));
  const schedule = (frequency) => act(() => apiPost(base, { frequency }, 'PUT'));
  function toggle(folder) {
    const folders = Object.fromEntries(data.folders.filter((f) => !f.blocked).map((f) => [f.path, f === folder ? !f.included : f.included]));
    return act(() => apiPost(base, { folders }, 'PUT'));
  }
  // Mídia: a pasta ganha um repositório próprio, copiado à parte. Pelo menos uma pasta comum continua no principal.
  $: mediaKeys = data?.media?.keys ?? [];
  $: isMedia = (f) => mediaKeys.includes(f.key);
  $: mediaOn = mediaKeys.length > 0;
  function toggleMedia(folder) {
    const media = Object.fromEntries(data.folders.filter((f) => f.included && !f.blocked).map((f) => [f.path, f === folder ? !isMedia(f) : isMedia(f)]));
    return act(() => apiPost(base, { media }, 'PUT'));
  }
  const toggleExterno = () => act(() => apiPost(base, { externo: !data.media.externo }, 'PUT'));

  async function restore(password) {
    busy = true; restoreError = '';
    try {
      await apiPost(`${base}/restore`, { password, snapshot: restoring.id, with_version: withVersion });
      restoring = null;
      await load();
      top?.scrollIntoView({ block: 'start' }); // O andamento aparece no começo da aba.
    } catch (e) { restoreError = e.message; }
    busy = false;
  }

  const otherVersion = (s) => isOtherVersion(s.info, data);
  function ask(s) { restoring = s; withVersion = otherVersion(s); restoreError = ''; }

  const place = (f, tr) => f.kind === 'volume' ? (f.anonymous ? tr('ap.backup.unnamedVolume') : tr('ap.backup.volume').replace('{name}', f.source)) : f.path;

  onMount(async () => {
    await load();
    try { sizes = (await api(`${base}/sizes`)).sizes; } catch { /* a lista funciona sem os tamanhos */ }
  });
</script>

{#if error}
  <p class="error" role="alert">{error}</p>
{:else if !data}
  <Loading text={$t('ap.backup.loading')} />
{:else}
  <div class="status" bind:this={top}>
    <span class="vl-badge vl-badge-{state.tone}">{state.label}</span>
    <p>{state.detail}</p>
  </div>

  {#each data.unsafe as u (u.service)}
    <div class="vl-alert vl-alert-red" role="alert">
      <strong>{$t('ap.backup.unsafeTitle')}</strong> {$t('ap.backup.unsafeBefore').replace('{service}', u.service)} <code>{u.files[0]}</code>. {$t('ap.backup.unsafeAfter')}
    </div>
  {/each}
  {#if data.pinned?.length}
    <p class="muted" role="status">
      <strong>{$t('ap.backup.pinnedTitle')}</strong> {$t('ap.backup.pinnedBody').replace('{names}', data.pinned.join(', '))}
    </p>
  {/if}
  {#if data.same_disk}
    <div class="vl-alert vl-alert-amber">{$t('ap.backup.sameDiskBefore')} <code>{data.location}</code>{$t('ap.backup.sameDiskAfter')}</div>
  {/if}
  {#if recent && !waiting}
    <div class="vl-alert vl-alert-{{ ok: 'green', warning: 'amber', failed: 'red' }[data.restored.state]}" role="status">
      {#if data.restored.state === 'failed'}{$t('ap.backup.restoreFailed').replace('{when}', when(data.restored.at)).replace('{message}', data.restored.message)}
      {:else}{$t('ap.backup.restored').replace('{from}', when(data.restored.from)).replace('{at}', when(data.restored.at))}{data.restored.message ? ` ${$t('ap.backup.restoredWarning').replace('{message}', data.restored.message)}` : ''}{/if}
    </div>
  {/if}

  <div class="row">
    <button class="vl-btn vl-btn-primary" type="button" disabled={busy || waiting} on:click={run}><DatabaseBackup size={14} /> {$t('ap.backup.runNow')}</button>
    <label class="freq">{$t('ap.backup.schedule')}
      <select class="vl-input" value={data.frequency} disabled={busy} on:change={(e) => schedule(e.currentTarget.value)}>
        {#each FREQUENCIES as f (f.id)}<option value={f.id}>{$t(f.apLabelKey ?? f.labelKey)}</option>{/each}
      </select>
    </label>
  </div>
  {#if waiting}
    <p class="muted" role="status">{job ? $t('ap.common.jobLine').replace('{kind}', jobKind).replace('{phase}', job.phase) : $t('ap.common.queue')}</p>
    <!-- Com porcentagem quando a etapa informa (download da imagem); sem ela, a barra só mostra que está andando. -->
    <Progress value={job?.percent ?? null} label={$t('ap.backup.progressLabel')} />
  {/if}
  {#if actionError}<p class="error" role="alert">{actionError}</p>{/if}
  <p class="muted">{$t('ap.backup.stopsNote')}{others.length ? ` ${$t('ap.backup.alsoStop').replace('{names}', others.join(', '))}` : ''}</p>

  <h3>{$t('ap.backup.whatCopied')}</h3>
  <ul>
    {#each data.folders as f (f.key)}
      <li>
        <label>
          <input type="checkbox" checked={f.included} disabled={busy || waiting || f.blocked} on:change={() => toggle(f)} />
          <span class="who">
            <strong>{place(f, $t)}</strong>
            <small>{f.uses.map((u) => u.dest).join(', ')}</small>
            {#if f.shared_with.length}<small>{$t('ap.backup.sharedWith').replace('{names}', f.shared_with.join(', '))}</small>{/if}
            {#if f.blocked}<small>{$t('ap.backup.blockedOwn')}</small>{/if}
          </span>
          {#if f.key in sizes}<small class="size">{formatSize(sizes[f.key], $t, $locale)}</small>{/if}
        </label>
        {#if f.included && !f.blocked}
          <label class="media-choice">
            <input type="checkbox" checked={isMedia(f)} disabled={busy || waiting} on:change={() => toggleMedia(f)} />
            <span>{$t('ap.backup.mediaChoice')}</span>
          </label>
        {/if}
      </li>
    {:else}
      <li class="muted">{$t('ap.backup.noFolders')}</li>
    {/each}
  </ul>

  {#if mediaOn}
    <h3>{$t('ap.backup.mediaTitle')}</h3>
    <label>
      <input type="checkbox" checked={data.media.externo} disabled={busy || waiting} on:change={toggleExterno} />
      <span>{$t('ap.backup.mediaExternal')}</span>
    </label>
    {#if !data.media.externo}
      <p class="warning" role="status">{$t('ap.backup.mediaOutside').replace('{when}', data.media.externo_em ? $t('ap.backup.mediaOutsideWhen').replace('{when}', when(data.media.externo_em)) : '')}</p>
    {:else if data.media.externo_em}
      <p class="muted">{$t('ap.backup.mediaLast').replace('{when}', when(data.media.externo_em))}</p>
    {/if}
  {/if}

  <h3>{$t('ap.backup.copies')}</h3>
  {#if data.error}<p class="error" role="alert">{data.error}</p>{/if}
  <ul>
    {#each data.snapshots as s (s.id)}
      <li class="copy">
        <span class="who"><strong>{when(s.at)}</strong><small>{reasonLabel(s, $t)} · {formatSize(s.size, $t, $locale)}{otherVersion(s) ? ` · ${$t('ap.backup.otherVersion')}` : ''}</small></span>
        <button class="vl-btn vl-btn-sm" type="button" disabled={busy || waiting} aria-label={$t('ap.backup.restoreAria').replace('{when}', when(s.at))} on:click={() => ask(s)}>{$t('ap.backup.restore')}</button>
      </li>
    {:else}
      {#if !data.error}<li class="muted">{$t('ap.backup.noCopies')}</li>{/if}
    {/each}
  </ul>
{/if}

{#if restoring}
  <PasswordDialog
    title={$t('ap.backup.restoreTitle').replace('{name}', data.app)}
    text={$t('ap.backup.restoreText').replace('{when}', when(restoring.at)).replace('{others}', others.length ? $t('ap.backup.restoreOthers').replace('{names}', others.join(', ')) : '')}
    button={$t('ap.backup.restore')} {busy} error={restoreError} onConfirm={restore} onCancel={() => (restoring = null)}>
    {#if otherVersion(restoring)}
      <label class="check"><input type="checkbox" bind:checked={withVersion} disabled={busy} /> {$t('ap.backup.withVersion')}</label>
      {#if withVersion}
        <p class="muted">{$t('ap.backup.withVersionOn')}</p>
      {:else}
        <p class="muted">{$t('ap.backup.withVersionOff')}</p>
      {/if}
    {/if}
  </PasswordDialog>
{/if}

<style>
  p { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
  .muted, small { font-size: 12px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  .status { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
  .vl-alert { margin-bottom: 10px; font-size: 13px; overflow-wrap: anywhere; }
  .row { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; margin: 12px 0; }
  .row + .muted { margin-top: 0; }
  .freq { display: flex; align-items: center; gap: 8px; font-size: 13px; }
  .freq select { width: auto; }
  h3 { margin: 22px 0 10px; font-size: 14px; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  li { padding: 10px; border: 1px solid var(--vl-border); border-radius: 10px; }
  li label, .copy { display: flex; align-items: center; gap: 10px; }
  .who { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .who strong { font-size: 13px; overflow-wrap: anywhere; }
  .size { white-space: nowrap; }
  .check { flex-direction: row; align-items: center; }
</style>
