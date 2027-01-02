<script>
  import { onMount } from 'svelte';
  import { ScrollText, RefreshCw } from 'lucide-svelte';
  import { t } from '../../../lib/i18n.js';
  import { api } from '../../../lib/api.js';
  import { renderNotes, dateText } from '../../../lib/release-notes.js';
  import Loading from '../../../components/Loading.svelte';

  let data = null;
  let loading = true;
  let failure = '';

  async function load() {
    loading = true;
    failure = '';
    try { data = await api('/api/host/release-notes'); }
    catch (e) { failure = e.message; }
    finally { loading = false; }
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><ScrollText size={16} /> {$t('cfg.notes.title')}</h3></div>
  {#if loading && !data}
    <Loading text={$t('cfg.notes.reading')} />
  {:else if failure && !data}
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={load}>{$t('common.retry')}</button></div>
  {:else if data}
    {#if data.erro}<p class="msg-warn">{$t('cfg.notes.partial').replace('{error}', data.erro)}</p>{/if}
    {#each data.versoes.filter((v, i, all) => !v.proxima || all.findIndex((x) => x.proxima) === i) as v, i (v.tag || `proxima-${i}`)}
      <details class="release" open={v.instalada || v.proxima}>
        <summary>
          <strong>{v.proxima ? $t('cfg.notes.next') : v.tag}</strong>
          {#if v.instalada}<span class="tag">{$t('cfg.notes.inUse')}</span>{/if}
          {#if v.titulo && !v.proxima}<span class="muted"> · {v.titulo}</span>{/if}
          {#if dateText(v.data)}<span class="muted"> · {dateText(v.data)}</span>{/if}
        </summary>
        <div class="notes vl-md">{@html renderNotes(v.texto)}</div>
        {#if v.link}<p><a href={v.link} target="_blank" rel="noopener noreferrer">{$t('cfg.notes.seeGithub')}</a></p>{/if}
      </details>
    {:else}
      <p class="muted">{$t('cfg.notes.none')}</p>
    {/each}
    <div class="row">
      <button class="vl-btn vl-btn-sm" disabled={loading} on:click={load}><RefreshCw size={14} /> {$t('cfg.notes.refreshList')}</button>
    </div>
  {/if}
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .notes { min-width: 0; overflow-wrap: anywhere; padding: 4px 0 10px; }
  .release { min-width: 0; border-top: 1px solid var(--vl-border); padding-top: 6px; }
  .release summary { cursor: pointer; padding: 6px 0; overflow-wrap: anywhere; }
  .tag { margin-left: 6px; padding: 0 6px; border-radius: 6px; border: 1px solid currentColor; font-size: 0.8em; }
  .muted { color: var(--vl-text-muted); }
</style>
