<script>
  import { onMount } from 'svelte';
  import { ScrollText, RefreshCw } from 'lucide-svelte';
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
  <div class="panel-head"><h3><ScrollText size={16} /> Notas de versão</h3></div>
  {#if loading && !data}
    <Loading text="Lendo as notas…" />
  {:else if failure && !data}
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={load}>Tentar de novo</button></div>
  {:else if data}
    {#if data.erro}<p class="msg-warn">Parte das notas não carregou: {data.erro}.</p>{/if}
    {#each data.versoes as v (v.tag || 'proxima')}
      <details class="release" open={v.instalada || v.proxima}>
        <summary>
          <strong>{v.proxima ? 'Próxima versão' : v.tag}</strong>
          {#if v.instalada}<span class="tag">em uso</span>{/if}
          {#if v.titulo && !v.proxima}<span class="muted"> · {v.titulo}</span>{/if}
          {#if dateText(v.data)}<span class="muted"> · {dateText(v.data)}</span>{/if}
        </summary>
        <div class="notes">{@html renderNotes(v.texto)}</div>
        {#if v.link}<p><a href={v.link} target="_blank" rel="noopener noreferrer">Ver a release no GitHub</a></p>{/if}
      </details>
    {:else}
      <p class="muted">Nenhuma nota encontrada.</p>
    {/each}
    <div class="row">
      <button class="vl-btn vl-btn-sm" disabled={loading} on:click={load}><RefreshCw size={14} /> Atualizar lista</button>
    </div>
  {/if}
</div>

<style>
  .notes :global(h4) { margin: 0.75rem 0 0.25rem; }
  .notes :global(ul) { margin: 0.25rem 0 0.5rem 1.2rem; padding: 0; }
  .notes :global(p) { margin: 0.25rem 0; }
  .notes { min-width: 0; overflow-wrap: anywhere; }
  .notes :global(code) { font-size: 0.9em; overflow-wrap: anywhere; }
  .release { min-width: 0; border-top: 1px solid var(--vl-border, rgba(127, 127, 127, 0.25)); padding-top: 0.4rem; }
  .release summary { cursor: pointer; padding: 0.4rem 0; overflow-wrap: anywhere; }
  .tag { margin-left: 0.4rem; padding: 0 0.4rem; border-radius: 6px; border: 1px solid currentColor; font-size: 0.8em; }
</style>
