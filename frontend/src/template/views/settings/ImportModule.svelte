<script>
  import { t } from '../../../lib/i18n.js';
  import { onMount } from 'svelte';
  import { ArrowDownToLine, KeyRound, ScanSearch, Trash2 } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  let keyConfigured = false;
  let keyText = '';
  let host = '';
  let user = '';
  let port = 22;
  let pasted = '';
  let mode = 'ssh';
  let plan = null;
  let selected = [];
  let acceptRisks = false;
  let stopSource = false;
  let busy = '';
  let results = null;

  onMount(async () => {
    try {
      keyConfigured = (await api('/api/import/key')).configured;
    } catch (e) { onError(e.message); }
  });

  async function saveKey() {
    busy = 'key';
    try {
      keyConfigured = (await apiPost('/api/import/key', { key: keyText }, 'PUT')).configured;
      keyText = '';
      onInfo($t('imp.keySaved'));
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  async function removeKey() {
    busy = 'key';
    try {
      keyConfigured = (await apiPost('/api/import/key', {}, 'DELETE')).configured;
      onInfo($t('imp.keyRemoved'));
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  function body() {
    return mode === 'ssh'
      ? { host, user, port: Number(port), apps: selected, accept_risks: acceptRisks, parar_origem: stopSource }
      : { inspect: pasted, apps: selected, accept_risks: acceptRisks };
  }

  function path(kind) {
    return `/api/import/${mode === 'ssh' ? 'ssh/' : ''}${kind}`;
  }

  async function read() {
    busy = 'read';
    results = null;
    try {
      plan = await apiPost(path('preview'), body());
      selected = plan.apps.filter((a) => a.status === 'pronto').map((a) => a.app_id);
    } catch (e) { onError(e.message); plan = null; }
    finally { busy = ''; }
  }

  async function apply() {
    if (!selected.length) return;
    busy = 'apply';
    try {
      results = await apiPost(path('apply'), body());
      onInfo($t('cfg.import.sent').replace('{count}', results.publicados.length));
    } catch (e) { onError(e.message); }
    finally { busy = ''; }
  }

  function toggle(id) {
    selected = selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id];
  }
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><KeyRound size={16} /> {$t('imp.oldKey')}</h3></div>
  <p class="muted">{$t('imp.keyHelp')}</p>
  {#if keyConfigured}
    <p class="muted">{$t('imp.keyAdded')}</p>
    <button class="vl-btn vl-btn-sm" disabled={busy === 'key'} on:click={removeKey}><Trash2 size={14} /> {$t('imp.removeKey')}</button>
  {:else}
    <label class="field">{$t('cfg.import.privateKey')}
      <textarea class="vl-input" rows="6" bind:value={keyText} autocomplete="off" spellcheck="false" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----"></textarea>
    </label>
    <button class="vl-btn vl-btn-sm" disabled={busy === 'key' || !keyText} on:click={saveKey}>
      {#if busy === 'key'}<Loading inline />{/if} {$t('cfg.import.saveKey')}
    </button>
  {/if}
</div>

<div class="panel vl-glass">
  <div class="panel-head"><h3><ArrowDownToLine size={16} /> {$t('imp.title')}</h3></div>
  <div class="tabs">
    <button class="vl-btn vl-btn-sm" class:active={mode === 'ssh'} on:click={() => { mode = 'ssh'; plan = null; }}>{$t('imp.bySsh')}</button>
    <button class="vl-btn vl-btn-sm" class:active={mode === 'paste'} on:click={() => { mode = 'paste'; plan = null; }}>{$t('imp.pasteInspect')}</button>
  </div>

  {#if mode === 'ssh'}
    <div class="row">
      <label class="field">{$t('imp.server')}<input class="vl-input" bind:value={host} placeholder={$t('imp.addressHint')} autocomplete="off" /></label>
      <label class="field">{$t('imp.user')}<input class="vl-input" bind:value={user} placeholder={$t('cfg.import.userPlaceholder')} autocomplete="off" /></label>
      <label class="field">{$t('imp.port')}<input class="vl-input" type="number" min="1" max="65535" bind:value={port} /></label>
    </div>
  {:else}
    <label class="field">{$t('imp.outputOf')} <code>docker inspect $(docker ps -aq)</code>
      <textarea class="vl-input" rows="6" bind:value={pasted} spellcheck="false"></textarea>
    </label>
  {/if}

  <button class="vl-btn" disabled={busy === 'read' || (mode === 'ssh' ? !host || !user : !pasted) || (mode === 'ssh' && !keyConfigured)} on:click={read}>
    {#if busy === 'read'}<Loading inline />{/if} <ScanSearch size={14} /> {$t('cfg.import.readShow')}
  </button>

  {#if plan}
    <p class="muted">{$t('cfg.import.summary').replace('{ready}', plan.resumo.prontos).replace('{review}', plan.resumo.revisar).replace('{ignored}', plan.resumo.ignorados)}</p>
    <ul class="apps">
      {#each plan.apps as app (app.source)}
        <li class:blocked={app.status !== 'pronto'}>
          <label>
            <input type="checkbox" disabled={app.status !== 'pronto'} checked={selected.includes(app.app_id)} on:change={() => toggle(app.app_id)} />
            <strong>{app.app_id}</strong> <span class="muted">{app.image} · {app.source}</span>
          </label>
          <span class="muted">{{ pronto: $t('cfg.import.status.ready'), revisar: $t('cfg.import.status.review'), ignorado: $t('cfg.import.status.ignored') }[app.status] ?? app.status}{app.reason ? `: ${app.reason}` : ''}</span>
          {#each app.warnings as w}<span class="warn">{w}</span>{/each}
          {#if app.data?.length}<span class="muted">{$t('cfg.import.dataToCopy').replace('{paths}', app.data.map((d) => d.to).join(', '))}</span>{/if}
        </li>
      {/each}
    </ul>
    <label class="field check"><input type="checkbox" bind:checked={acceptRisks} /> {$t('imp.confirmAccess')}</label>
    <p class="muted">{$t('imp.copyHelp')}</p>
    {#if mode === 'ssh'}<label class="field check"><input type="checkbox" bind:checked={stopSource} /> {$t('imp.stopOld')}</label>{/if}
    <button class="vl-btn" disabled={busy === 'apply' || !selected.length} on:click={apply}>
      {#if busy === 'apply'}<Loading inline />{/if} {$t('cfg.import.publish').replace('{count}', selected.length)}
    </button>
  {/if}

  {#if results}
    <p class="muted">{$t('cfg.import.published').replace('{apps}', results.publicados.join(', ') || $t('cfg.import.none'))}</p>
    {#each results.falhas as f}<p class="warn">{f.app}: {f.motivo}</p>{/each}
  {/if}
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel > .vl-btn { align-self: flex-start; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .warn { font-size: 13px; color: var(--vl-text-muted); }
  .field { display: flex; flex-direction: column; gap: 6px; font-size: 13px; color: var(--vl-text-muted); }
  .field.check { flex-direction: row; align-items: center; }
  .row { display: grid; grid-template-columns: 2fr 1fr 90px; gap: 10px; }
  .tabs { display: flex; gap: 8px; }
  .tabs .active { background: var(--vl-accent-soft); color: var(--vl-accent-text); }
  .apps { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .apps li { display: flex; flex-direction: column; gap: 4px; padding: 10px; border-radius: 10px; border: 1px solid var(--vl-border, #0002); }
  .apps li.blocked { opacity: 0.7; }
  .apps label { display: flex; align-items: center; gap: 8px; }
</style>
