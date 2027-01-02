<script>
  import { t, locale } from '../../../lib/i18n.js';
  import { onDestroy, onMount } from 'svelte';
  import { Trash2 } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';

  export let onDone = () => {};

  // O Docker tem o próprio módulo, com as opções de imagens; aqui ficam as demais ações fixas.
  const SKIP = ['docker'];

  let items = null, failed = false, cancelled = false, calculating = false;
  let controller = null; // cancelar/sair da seção aborta o cálculo, nunca a navegação
  let target = null, asking = false, busy = false, error = '', message = '';

  const size = (bytes) => bytes >= 1e9
    ? `${(bytes / 1e9).toLocaleString($locale, { maximumFractionDigits: 1 })} GB`
    : `${Math.round(bytes / 1e6)} MB`;

  async function load() {
    failed = false;
    cancelled = false;
    calculating = true;
    controller?.abort();
    controller = new AbortController();
    try {
      const data = await api('/api/host/cleanup', { signal: controller.signal, timeoutMs: 45000 });
      items = data.items.filter((i) => !SKIP.includes(i.id));
    } catch (e) {
      if (e?.name === 'AbortError' && cancelled) items = null;
      else if (e?.name !== 'AbortError') failed = true;
    } finally { calculating = false; }
  }

  function cancelLoad() {
    cancelled = true;
    controller?.abort();
  }

  function ask(item) { target = item; asking = true; error = ''; message = ''; }

  async function run(password) {
    busy = true; error = '';
    try {
      message = (await apiPost('/api/host/cleanup/run', { password, item: target.id })).message;
      asking = false;
      await load();
      onDone();
    } catch (e) { error = e.message; }
    finally { busy = false; }
  }

  onMount(load);
  onDestroy(() => controller?.abort());
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><Trash2 size={16} /> {$t('clean.title')}</h3></div>
  {#if failed}
    <p class="msg-error" role="alert">{$t('clean.error')}</p>
    <div><button class="vl-btn" on:click={load}>{$t('common.retry')}</button></div>
  {:else if cancelled && !items}
    <p class="muted">{$t('clean.cancelled')}</p>
    <div><button class="vl-btn" on:click={load}>{$t('clean.calculateAgain')}</button></div>
  {:else if !items}
    <div class="calculating">
      <Loading inline text={$t('clean.calculating')} />
      <button class="vl-btn vl-btn-sm" type="button" disabled={!calculating} on:click={cancelLoad}>{$t('common.cancel')}</button>
    </div>
    <p class="muted">{$t('clean.calculatingHelp')}</p>
  {:else}
    <p>{$t('clean.help')}</p>
    <ul>
      {#each items as item (item.id)}
        <li>
          <div class="info">
            <span>{item.title}</span>
            <span class="hint">{item.detail}</span>
            {#if item.error}<span class="msg-error">{item.error}</span>{/if}
            {#if item.sample.length}
              <details><summary>{$t('cfg.cleanup.seeLargest').replace('{count}', item.count)}</summary>
                <ul class="sample">{#each item.sample as s (s.path)}<li><span>{s.path}</span><span class="muted">{size(s.size)}</span></li>{/each}</ul>
              </details>
            {/if}
          </div>
          <div class="side">
            <span class="muted">{item.error ? '' : size(item.bytes)}</span>
            <button class="vl-btn" disabled={!!item.error || item.bytes === 0} on:click={() => ask(item)}>{$t('common.clean')}</button>
          </div>
        </li>
      {/each}
    </ul>
    {#if message}<p class="msg-ok" role="status">{message}</p>{/if}
  {/if}
</div>

{#if asking && target}
  <PasswordDialog
    title={`${$t('common.clean')}: ${target.title.toLowerCase()}`}
    text={$t('cfg.cleanup.deleteText').replace('{size}', size(target.bytes)).replace('{count}', target.count).replace('{detail}', target.detail)}
    button={$t('clean.now')} {busy} {error} onConfirm={run} onCancel={() => (asking = false)} />
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  p { margin: 0; font-size: 14px; }
  .muted { color: var(--vl-text-muted); white-space: nowrap; }
  .hint { color: var(--vl-text-muted); font-size: 12px; }
  .msg-error { color: var(--vl-red); }
  .msg-ok { color: var(--vl-green); }
  .calculating { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; font-size: 13px; }
  li { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
  .info { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
  .info > span:first-child { font-weight: 600; }
  .side { display: flex; flex-direction: column; align-items: flex-end; gap: 6px; }
  .sample { margin-top: 8px; gap: 6px; }
  .sample span:first-child { overflow-wrap: anywhere; }
  details { font-size: 12px; }
  summary { cursor: pointer; }
</style>
