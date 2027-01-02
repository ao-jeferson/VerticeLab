<script>
  // Atualização de um app: versão nova, atualizar com backup antes, automático e ignorar.
  import { onDestroy, onMount } from 'svelte';
  import { ArrowUpCircle } from 'lucide-svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { appBackups, appUpdates, containers } from '../../lib/live.js';
  import { downloadText, lastResult, targets, updateState } from '../../lib/updates.js';
  import { formatWhen } from '../../lib/versions.js';
  import Loading from '../Loading.svelte';
  import { locale, t } from '../../lib/i18n.js';
  export let app;

  const base = `/api/app-updates/${encodeURIComponent(app.id)}`;
  let data = null, error = '', actionError = '', busy = '', acceptLoss = false;
  let timer, alive = true;
  onDestroy(() => { alive = false; clearTimeout(timer); });

  $: job = data?.job?.app === app.id ? data.job : null;
  $: waiting = Boolean(job) || Boolean(data?.queue?.includes(app.id));
  $: state = data && updateState(data, $t);
  $: result = data && lastResult(data.last, $t, $locale);
  $: minor = data ? targets(data.services, false, $t) : [];
  $: major = data ? targets(data.services, true, $t) : [];
  $: unread = data ? data.services.filter((s) => s.error) : [];
  $: blocked = Boolean(busy) || waiting || (data?.unsafe.length > 0 && !acceptLoss);
  $: jobKind = job ? $t(job.kind === 'update' ? 'ap.common.jobUpdate' : job.kind === 'restore' ? 'ap.common.jobRestore' : 'ap.common.jobBackup') : '';

  async function load() {
    try { data = await api(base); error = ''; }
    catch (e) { error = e.message; }
    follow();
  }

  // Durante a operação só o andamento é consultado. Ao terminar, lê tudo de novo.
  function follow() {
    clearTimeout(timer);
    if (!alive || (!data?.job && !data?.queue?.length)) return;
    timer = setTimeout(async () => {
      const before = waiting;
      try { data = { ...data, ...await api('/api/app-backups/status') }; } catch { /* tenta de novo no próximo ciclo */ }
      if (before && data.job?.app !== app.id && !data.queue.includes(app.id)) {
        for (const store of [appBackups, appUpdates, containers]) store.refresh();
        return load();
      }
      follow();
    }, 2000);
  }

  async function act(name, path, body, method) {
    busy = name; actionError = '';
    try { await apiPost(`${base}${path}`, body, method); await load(); appUpdates.refresh(); }
    catch (e) { actionError = e.message; }
    busy = '';
  }

  const run = (isMajor) => act('run', '/run', { major: isMajor, accept_data_loss: acceptLoss });
  const options = (values) => act('options', '', values, 'PUT');
  onMount(load);
</script>

{#if error}
  <p class="error" role="alert">{error}</p>
{:else if !data}
  <Loading text={$t('ap.update.loading')} />
{:else}
  <div class="status">
    <span class="vl-badge vl-badge-{state.tone}">{state.label}</span>
    <p class="muted">{data.checked_at ? $t('ap.update.checkedAt').replace('{when}', formatWhen(new Date(data.checked_at * 1000).toISOString(), undefined, false, $locale)) : $t('ap.update.notCheckedYet')}</p>
    <button class="vl-btn vl-btn-sm" type="button" disabled={Boolean(busy) || waiting} on:click={() => act('check', '/check', {})}>{busy === 'check' ? $t('ap.update.checking') : $t('ap.update.checkNow')}</button>
  </div>

  {#if waiting}<Loading inline text={job ? $t('ap.common.jobLine').replace('{kind}', jobKind).replace('{phase}', job.phase) : $t('ap.common.queue')} />{/if}
  {#if result && !waiting}<div class="vl-alert vl-alert-{result.tone}" role="status">{result.text}</div>{/if}

  {#each data.unsafe as u (u.service)}
    <div class="vl-alert vl-alert-red" role="alert">
      <strong>{$t('ap.update.unsafeTitle')}</strong> {$t('ap.backup.unsafeBefore').replace('{service}', u.service)} <code>{u.files[0]}</code>. {$t('ap.update.unsafeAfter')}
      {#if minor.length || major.length}<label class="check"><input type="checkbox" bind:checked={acceptLoss} disabled={waiting} /> {$t('ap.update.acceptLoss')}</label>{/if}
    </div>
  {/each}

  {#if minor.length}
    <section>
      <h3>{$t('ap.update.newVersion')}</h3>
      <ul>{#each minor as t (t.name)}<li><strong>{t.name}</strong><span>{t.text}</span></li>{/each}</ul>
      {#if data.failed_before}<p class="warn">{$t('ap.update.failedBefore')}</p>{/if}
      <div class="row">
        <button class="vl-btn vl-btn-primary" type="button" disabled={blocked} on:click={() => run(false)}><ArrowUpCircle size={14} /> {$t('ap.update.update')}</button>
        <button class="vl-btn" type="button" disabled={Boolean(busy) || waiting} on:click={() => options({ ignore: !data.ignored })}>{data.ignored ? $t('ap.update.notifyAgain') : $t('ap.update.ignore')}</button>
      </div>
      <p class="muted">{$t('ap.update.note')} {downloadText(minor, $t, $locale)}</p>
    </section>
  {/if}

  {#if major.length}
    <section>
      <h3>{$t('ap.update.majorTitle')}</h3>
      <ul>{#each major as t (t.name)}<li><strong>{t.name}</strong><span>{t.text}</span></li>{/each}</ul>
      <div class="row">
        <button class="vl-btn" type="button" disabled={blocked} on:click={() => run(true)}><ArrowUpCircle size={14} /> {$t('ap.update.updateMajor')}</button>
        {#if !minor.length}<button class="vl-btn" type="button" disabled={Boolean(busy) || waiting} on:click={() => options({ ignore: !data.ignored })}>{data.ignored ? $t('ap.update.notifyAgain') : $t('ap.update.ignore')}</button>{/if}
      </div>
      <p class="muted">{$t('ap.update.majorNote')} {downloadText(major, $t, $locale)}</p>
    </section>
  {/if}

  {#if unread.length}
    <h3>{$t('ap.update.unreadTitle')}</h3>
    <ul>{#each unread as s (s.service)}<li><strong>{s.service}</strong><span>{s.error}</span></li>{/each}</ul>
  {/if}

  <h3>{$t('ap.update.autoTitle')}</h3>
  <label class="check"><input type="checkbox" checked={data.auto} disabled={Boolean(busy)} on:change={(e) => options({ auto: e.currentTarget.checked })} /> {$t('ap.update.autoLabel')}</label>
  <p class="muted">{$t('ap.update.autoNote').replace('{hour}', String(data.hour).padStart(2, '0'))}{data.unsafe.length ? ` ${$t('ap.update.autoUnsafe')}` : ''}</p>
  {#if actionError}<p class="error" role="alert">{actionError}</p>{/if}
{/if}

<style>
  p { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
  .muted { font-size: 12px; color: var(--vl-text-muted); }
  .error { color: var(--vl-red); }
  .warn { color: var(--vl-amber); margin-bottom: 10px; }
  .status { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
  .status p { flex: 1 1 0; min-width: 120px; }
  .vl-alert { margin: 10px 0; font-size: 13px; overflow-wrap: anywhere; }
  h3 { margin: 22px 0 10px; font-size: 14px; }
  ul { list-style: none; margin: 0 0 12px; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  li { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; padding: 10px; border: 1px solid var(--vl-border); border-radius: 10px; font-size: 13px; overflow-wrap: anywhere; }
  li span { color: var(--vl-text-muted); }
  .row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
  .check { display: flex; align-items: center; gap: 8px; margin: 8px 0; font-size: 13px; }
</style>
