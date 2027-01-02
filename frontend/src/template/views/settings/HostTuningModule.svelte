<script>
  import { onMount } from 'svelte';
  import { locale, t } from '../../../lib/i18n.js';
  import { Gauge } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import PasswordDialog from '../../../components/PasswordDialog.svelte';

  export let onDone = () => {};

  let items = null, failed = false;
  let pending = null, busy = false, error = '', message = '';

  const size = (bytes) => bytes >= 1e9
    ? `${(bytes / 1e9).toLocaleString($locale, { maximumFractionDigits: 1 })} GB`
    : `${Math.round(bytes / 1e6)} MB`;

  async function load() {
    failed = false;
    try { items = (await api('/api/host/tuning')).items; } catch { failed = true; }
  }

  async function apply(password) {
    busy = true; error = '';
    try {
      const url = pending.orphan ? '/api/host/orphans/delete' : '/api/host/tuning/apply';
      const body = pending.orphan ? { password, name: pending.orphan } : { password, id: pending.id };
      message = (await apiPost(url, body)).message;
      pending = null;
      await load();
      onDone();
    } catch (e) { error = e.message; }
    finally { busy = false; }
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><Gauge size={16} /> {$t('cfg.tuning.title')}</h3></div>
  {#if failed}
    <p class="msg-error" role="alert">{$t('cfg.tuning.readError')}</p>
    <div><button class="vl-btn" on:click={load}>{$t('common.retry')}</button></div>
  {:else if !items}
    <Loading inline text={$t('cfg.tuning.checking')} />
  {:else if !items.length}
    <p>{$t('cfg.tuning.nothing')}</p>
  {:else}
    <p class="muted">{$t('cfg.tuning.adminOnly')}</p>
    <ul>
      {#each items as item (item.title)}
        <li>
          <div class="text"><strong>{item.title}</strong><span class="muted">{item.detail}</span></div>
          {#if item.apply}
            <button class="vl-btn vl-btn-sm" on:click={() => { pending = item; error = ''; message = ''; }}>
              {$t('cfg.tuning.apply')}{item.size ? ` (${size(item.size)})` : ''}
            </button>
          {:else if item.orphan}
            <button class="vl-btn vl-btn-sm" on:click={() => { pending = item; error = ''; message = ''; }}>{$t('cfg.tuning.deleteForever')}</button>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
  {#if message}<p class="msg-ok" role="status">{message}</p>{/if}
</div>

{#if pending}
  <PasswordDialog
    title={pending.orphan ? $t('cfg.tuning.deleteName').replace('{name}', pending.orphan) : $t('cfg.tuning.applyName').replace('{name}', pending.title)}
    text={pending.orphan
      ? $t('cfg.tuning.deleteText').replace('{name}', pending.orphan)
      : $t('cfg.tuning.applyText').replace('{action}', pending.title.toLowerCase())}
    button={pending.orphan ? $t('cfg.tuning.deleteNow') : $t('cfg.tuning.applyNow')} {busy} {error} onConfirm={apply} onCancel={() => (pending = null)} />
{/if}

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; }
  p { margin: 0; font-size: 14px; }
  .muted { color: var(--vl-text-muted); }
  .msg-error { color: var(--vl-red); }
  .msg-ok { color: var(--vl-green); }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 12px; font-size: 13px; }
  li { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .text { display: flex; flex-direction: column; gap: 2px; }
</style>
