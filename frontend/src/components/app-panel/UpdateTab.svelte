<script>
  // Atualização de um app: versão nova, atualizar com backup antes, automático e ignorar.
  import { onDestroy, onMount } from 'svelte';
  import { ArrowUpCircle } from 'lucide-svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { appBackups, appUpdates, containers } from '../../lib/live.js';
  import { downloadText, lastResult, targets, updateState } from '../../lib/updates.js';
  import { formatWhen } from '../../lib/versions.js';
  import Loading from '../Loading.svelte';
  import { t, locale } from '../../lib/i18n.js';
  export let app;

  const base = `/api/app-updates/${encodeURIComponent(app.id)}`;
  let data = null, error = '', actionError = '', busy = '', acceptLoss = false;
  let timer, alive = true;
  onDestroy(() => { alive = false; clearTimeout(timer); });

  $: job = data?.job?.app === app.id ? data.job : null;
  $: waiting = Boolean(job) || Boolean(data?.queue?.includes(app.id));
  $: state = data && updateState(data);
  $: result = data && lastResult(data.last, $t, $locale);
  $: minor = data ? targets(data.services, false, $t) : [];
  $: major = data ? targets(data.services, true, $t) : [];
  $: unread = data ? data.services.filter((s) => s.error) : [];
  $: blocked = Boolean(busy) || waiting || (data?.unsafe.length > 0 && !acceptLoss);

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
  <Loading text={$t('av.update.searching')} />
{:else}
  <div class="status">
    <span class="vl-badge vl-badge-{state.tone}">{$t(state.labelKey)}</span>
    <p class="muted">{data.checked_at ? $t('av.update.checkedAt').replace('{when}', formatWhen(new Date(data.checked_at * 1000).toISOString(), undefined, false, $locale)) : $t('av.update.notChecked')}</p>
    <button class="vl-btn vl-btn-sm" type="button" disabled={Boolean(busy) || waiting} on:click={() => act('check', '/check', {})}>{$t(busy === 'check' ? 'av.update.checking' : 'av.update.checkNow')}</button>
  </div>

  {#if waiting}<Loading inline text={job ? `${$t(job.kind === 'update' ? 'av.update.jobUpdate' : job.kind === 'restore' ? 'av.update.jobRestore' : 'av.update.jobBackup')}: ${job.phase}…` : $t('av.update.queueWaiting')} />{/if}
  {#if result && !waiting}<div class="vl-alert vl-alert-{result.tone}" role="status">{result.text}</div>{/if}

  {#each data.unsafe as u (u.service)}
    <div class="vl-alert vl-alert-red" role="alert">
      <strong>{$t('av.update.unsafeTitle')}</strong> {$t('av.update.unsafeBody').replace('{service}', u.service).replace('{file}', u.files[0])}
      {#if minor.length || major.length}<label class="check"><input type="checkbox" bind:checked={acceptLoss} disabled={waiting} /> {$t('av.update.updateAnywayLose')}</label>{/if}
    </div>
  {/each}

  {#if minor.length}
    <section>
      <h3>{$t('av.update.newVersion')}</h3>
      <ul>{#each minor as t (t.name)}<li><strong>{t.name}</strong><span>{t.text}</span></li>{/each}</ul>
      {#if data.failed_before}<p class="warn">{$t('av.update.failedBefore')}</p>{/if}
      <div class="row">
        <button class="vl-btn vl-btn-primary" type="button" disabled={blocked} on:click={() => run(false)}><ArrowUpCircle size={14} /> {$t('av.update.update')}</button>
        <button class="vl-btn" type="button" disabled={Boolean(busy) || waiting} on:click={() => options({ ignore: !data.ignored })}>{$t(data.ignored ? 'av.update.notifyAgain' : 'av.update.ignoreVersion')}</button>
      </div>
      <p class="muted">{$t('av.update.help')} {downloadText(minor, $t, $locale)}</p>
    </section>
  {/if}

  {#if major.length}
    <section>
      <h3>{$t('av.update.majorTitle')}</h3>
      <ul>{#each major as t (t.name)}<li><strong>{t.name}</strong><span>{t.text}</span></li>{/each}</ul>
      <div class="row">
        <button class="vl-btn" type="button" disabled={blocked} on:click={() => run(true)}><ArrowUpCircle size={14} /> {$t('av.update.updateMajor')}</button>
        {#if !minor.length}<button class="vl-btn" type="button" disabled={Boolean(busy) || waiting} on:click={() => options({ ignore: !data.ignored })}>{$t(data.ignored ? 'av.update.notifyAgain' : 'av.update.ignoreVersion')}</button>{/if}
      </div>
      <p class="muted">{$t('av.update.majorHelp')} {downloadText(major, $t, $locale)}</p>
    </section>
  {/if}

  {#if unread.length}
    <h3>{$t('av.update.unverifiedTitle')}</h3>
    <ul>{#each unread as s (s.service)}<li><strong>{s.service}</strong><span>{s.error}</span></li>{/each}</ul>
  {/if}

  <h3>{$t('av.update.autoTitle')}</h3>
  <label class="check"><input type="checkbox" checked={data.auto} disabled={Boolean(busy)} on:change={(e) => options({ auto: e.currentTarget.checked })} /> {$t('av.update.autoLabel')}</label>
  <p class="muted">{$t('av.update.autoHelp').replace('{hour}', String(data.hour).padStart(2, '0'))}{data.unsafe.length ? $t('av.update.autoUnsafe') : ''}</p>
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
