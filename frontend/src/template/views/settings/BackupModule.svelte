<script>
  import { t, locale } from '../../../lib/i18n.js';
  // Backup de todos os apps: destino, horário, chave de recuperação e situação de cada um.
  import { DatabaseBackup, KeyRound } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { appBackups, installedApps } from '../../../lib/live.js';
  import { backupState, FREQUENCIES, formatSize } from '../../../lib/backup.js';
  import { openAppPanel } from '../../store.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';
  import Collapsible from '../../../components/Collapsible.svelte';
  import { countBadge, searchForcesOpen } from '../../../lib/collapse.js';

  const HOURS = Array.from({ length: 24 }, (_, h) => h);
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;

  let form = null, busy = false, error = '', message = '';
  let asking = false, keyError = '', key = '', typedKey = '';
  let query = '';
  $: shownApps = (view?.apps ?? []).filter((a) => !query.trim() || a.app.toLowerCase().includes(query.trim().toLowerCase()));

  $: view = $appBackups.data;
  // Só preenche uma vez: a leitura periódica não pode apagar o que a pessoa digita.
  $: if (view && !form) form = { hour: view.settings.hour, location: view.settings.location, mirror: view.settings.mirror ?? '' };
  // Prévia da cópia externa: tamanho de cada app e espaço livre no destino. Lê uma vez por destino.
  let preview = null, previewFor = '', previewError = '';
  $: if (view?.settings.mirror && view.settings.mirror !== previewFor) loadPreview(view.settings.mirror);
  async function loadPreview(target) {
    previewFor = target; preview = null; previewError = '';
    try { preview = await api('/api/app-backups/mirror-preview'); }
    catch (e) { previewError = e.message; }
  }
  $: scheduled = view?.apps.filter((a) => a.frequency !== 'off').length ?? 0;

  async function send(path, body, method, done) {
    busy = true; error = ''; message = '';
    try { await apiPost(path, body, method); message = done; await appBackups.refresh(); }
    catch (e) { error = e.message; }
    busy = false;
  }

  const save = () => send('/api/app-backups/settings', { ...form, timezone: zone }, 'PUT', $t('backup.saved'));
  const scheduleAll = (frequency) => send('/api/app-backups/schedule', { frequency }, 'POST',
    frequency === 'off' ? $t('backup.scheduleOff') : $t('backup.scheduleOn'));
  async function connect() {
    await send('/api/app-backups/connect', { key: typedKey }, 'POST', $t('backup.existingLinked'));
    if (!error) typedKey = '';
  }

  async function reveal(password) {
    busy = true; keyError = '';
    try { key = (await apiPost('/api/app-backups/recovery-key', { password })).key; asking = false; }
    catch (e) { keyError = e.message; }
    busy = false;
  }

  function open(name) {
    const app = $installedApps.data?.find((a) => a.id === name && !a.platform);
    if (app) openAppPanel(app, 'backup');
  }
</script>

<div class="panel vl-glass">
  <h3><DatabaseBackup size={16} /> {$t('backup.title')}</h3>
  {#if !view || !form}
    {#if $appBackups.error}<p class="error" role="alert">{$t('cfg.backup.readError').replace('{error}', $appBackups.error)}</p>{:else}<Loading inline text={$t('backup.reading')} />{/if}
  {:else}
    <p>{$t('backup.retention')}</p>
    <form on:submit|preventDefault={save}>
      <label>{$t('cfg.backup.destFolder')}
        <input class="vl-input" bind:value={form.location} autocomplete="off" autocapitalize="none" spellcheck="false" disabled={busy} />
      </label>
      <label>{$t('cfg.backup.externalOpt')}
        <input class="vl-input" bind:value={form.mirror} placeholder={$t('backup.exPath')} autocomplete="off" autocapitalize="none" spellcheck="false" disabled={busy} />
      </label>
      <label class="hour">{$t('cfg.backup.time')}
        <select class="vl-input" bind:value={form.hour} disabled={busy}>{#each HOURS as h (h)}<option value={h}>{String(h).padStart(2, '0')}:00</option>{/each}</select>
      </label>
      <button class="vl-btn" disabled={busy}>{$t('common.save')}</button>
    </form>
    <p class="muted">{$t('backup.diskHelp')}</p>
    <p class="muted">{$t('backup.externalHelp')}</p>
    {#if view?.settings.mirror}
      <section class="mirror-preview" aria-label={$t('cfg.backup.previewAria')}>
        <h4>{$t('cfg.backup.externalAt').replace('{path}', view.settings.mirror)}</h4>
        {#if previewError}<p class="error" role="alert">{previewError}</p>
        {:else if !preview}<p class="muted">{$t('cfg.backup.measuring')}</p>
        {:else}
          <p>{preview.error || (preview.free == null ? '' : $t('cfg.backup.repoFree').replace('{used}', formatSize(preview.used)).replace('{free}', formatSize(preview.free)))}</p>
          {#if preview.apps.length}
            <ul>{#each preview.apps as a (a.app)}<li>{a.app}: {a.size ? formatSize(a.size) : $t('cfg.backup.noBackupYet')}</li>{/each}</ul>
          {/if}
        {/if}
      </section>
    {/if}
    {#if message}<p class="ok" role="status">{message}</p>{/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}

    <h4>{$t('backup.schedule')}</h4>
    <p>{scheduled ? $t('cfg.backup.scheduledCount').replace('{count}', scheduled).replace('{total}', view.apps.length) : $t('backup.noSchedule')} {$t('cfg.backup.pauseNote')}</p>
    <div class="row">
      {#each FREQUENCIES as f (f.id)}
        <button class="vl-btn vl-btn-sm" type="button" disabled={busy || !view.apps.length} on:click={() => scheduleAll(f.id)}>{f.id === 'off' ? $t('backup.offAll') : $t('cfg.backup.allApps').replace('{label}', $t(f.labelKey))}</button>
      {/each}
    </div>
    <Collapsible id="backup-apps" title={$t('cfg.backup.appsInCopy')} badge={countBadge(shownApps.length, view.apps.length)} forceOpen={searchForcesOpen(query)}>
    <label class="search"><input class="vl-input" type="search" placeholder={$t('cfg.backup.searchApp')} bind:value={query} aria-label={$t('cfg.backup.searchAppAria')} /></label>
    <p class="muted">{$t('cfg.backup.countNote').replace('{shown}', shownApps.length).replace('{total}', view.apps.length).replace('{search}', query ? $t('cfg.backup.inSearch') : '')}</p>
    <ul>
      {#each shownApps as a (a.app)}
        {@const s = ($locale, backupState(a))}
        <li><button type="button" on:click={() => open(a.app)}>
          <span class="who"><strong>{a.app}</strong><small>{s.detail}</small></span>
          <small>{$t(FREQUENCIES.find((f) => f.id === a.frequency)?.labelKey ?? 'cfg.backup.freq.off')}</small>
          <span class="vl-badge vl-badge-{s.tone}">{s.label}</span>
        </button></li>
      {:else}
        <li class="muted">{$t('backup.noApps')}</li>
      {/each}
    </ul>
    </Collapsible>
  {/if}
</div>

{#if view}
  <div class="panel vl-glass">
    <h3><KeyRound size={16} /> {$t('backup.recoveryKey')}</h3>
    {#if view.settings.ready}
      <p>{$t('backup.keyWarn')}</p>
      {#if key}<p><code>{key}</code></p><div><button class="vl-btn vl-btn-sm" type="button" on:click={() => (key = '')}>{$t('backup.hide')}</button></div>
      {:else}<div><button class="vl-btn vl-btn-sm" type="button" on:click={() => { asking = true; keyError = ''; }}>{$t('backup.showKey')}</button></div>{/if}
    {:else}
      <p>{$t('backup.key.created')} <code>{view.settings.location}</code>{$t('backup.key.existing')}</p>
      <form on:submit|preventDefault={connect}>
        <label>{$t('backup.existingKey')} <input class="vl-input" type="password" autocomplete="off" bind:value={typedKey} disabled={busy} /></label>
        <button class="vl-btn" disabled={busy || !typedKey}>{$t('common.on')}</button>
      </form>
    {/if}
  </div>
{/if}

{#if asking}
  <PasswordDialog title={$t('backup.showKeyTitle')} text={$t('backup.showKeyText')} button={$t('common.show')} {busy} error={keyError} onConfirm={reveal} onCancel={() => (asking = false)} />
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  h4 { margin: 8px 0 0; font-size: 13px; }
  p { margin: 0; font-size: 14px; overflow-wrap: anywhere; }
  .muted, small { font-size: 13px; color: var(--vl-text-muted); }
  .ok { color: var(--vl-green); }
  .error { color: var(--vl-red); }
  form { display: flex; align-items: flex-end; flex-wrap: wrap; gap: 10px; }
  form label { flex: 1 1 220px; display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--vl-text-muted); }
  form .hour { flex: 0 0 110px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
  li button { width: 100%; display: flex; align-items: center; gap: 10px; padding: 9px 10px; border: 1px solid var(--vl-border); border-radius: 10px; background: none; color: var(--vl-text); font: inherit; text-align: left; cursor: pointer; }
  li button:hover { background: var(--vl-surface-hover); }
  .who { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .who strong { font-size: 13px; }
  .who small { overflow-wrap: anywhere; }
  .search .vl-input { width: 100%; }
</style>
