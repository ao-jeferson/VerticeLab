<script>
  import { onMount } from 'svelte';
  import { ShieldCheck, RefreshCw } from 'lucide-svelte';
  import { t } from '../../../lib/i18n.js';
  import { api } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';

  let data = null;
  let loading = true;
  let failure = '';

  async function load() {
    loading = true;
    failure = '';
    try { data = await api('/api/host/conferencias'); }
    catch (e) { failure = e.message; }
    finally { loading = false; }
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><ShieldCheck size={16} /> {$t('cfg.checks.title')}</h3></div>
  <p class="muted">{$t('cfg.checks.readOnly')}</p>
  {#if loading && !data}
    <Loading text={$t('cfg.checks.checking')} />
  {:else if failure && !data}
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={load}>{$t('common.retry')}</button></div>
  {:else if data}
    {#if data.ok}
      <p>{$t('cfg.checks.allOk')}</p>
    {:else}
      {#if !data.env.ok}
        <p class="msg-warn">{data.env.caminho}: {data.env.aviso}{data.env.modo ? $t('cfg.checks.mode').replace('{mode}', data.env.modo) : ''}.</p>
      {/if}
      {#if data.gravaveis_por_todos.length}
        <p class="msg-warn">{$t('cfg.checks.worldWritable')}</p>
        <ul class="lista">
          {#each data.gravaveis_por_todos as caminho (caminho)}<li><code>{caminho}</code></li>{/each}
        </ul>
      {/if}
    {/if}
    <div class="row">
      <button class="vl-btn vl-btn-sm" disabled={loading} on:click={load}><RefreshCw size={14} /> {$t('cfg.checks.again')}</button>
    </div>
  {/if}
</div>

<style>
  .lista { margin: 0; padding-left: 1.2rem; display: flex; flex-direction: column; gap: 4px; overflow-wrap: anywhere; }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; }
  .msg-warn { color: var(--vl-amber); overflow-wrap: anywhere; margin: 0; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
</style>
