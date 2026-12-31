<script>
  import { onMount } from 'svelte';
  import { ScrollText, RefreshCw } from 'lucide-svelte';
  import { api } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';
  import Collapsible from '../../../components/Collapsible.svelte';
  import { countBadge } from '../../../lib/collapse.js';

  let data = null;
  let loading = true;
  let failure = '';

  async function load() {
    loading = true;
    failure = '';
    try { data = await api('/api/host/logs-tamanho'); }
    catch (e) { failure = e.message; }
    finally { loading = false; }
  }

  function tamanho(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    const unidades = ['KB', 'MB', 'GB', 'TB'];
    let valor = bytes / 1024;
    let i = 0;
    while (valor >= 1024 && i < unidades.length - 1) { valor /= 1024; i += 1; }
    return `${valor.toFixed(valor < 10 ? 1 : 0)} ${unidades[i]}`;
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><ScrollText size={16} /> Tamanho dos logs</h3></div>
  <p class="muted">Só mostra o tamanho: nada aqui é apagado ou girado.</p>
  {#if loading && !data}
    <Loading text="Medindo os logs…" />
  {:else if failure && !data}
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={load}>Tentar de novo</button></div>
  {:else if data}
    <p>Sistema (journald): <strong>{tamanho(data.journal)}</strong> · Containers: <strong>{tamanho(data.total_containers)}</strong></p>
    {#if data.containers.length}
      <Collapsible id="logs-containers" title="Logs por container" badge={countBadge(data.containers.length)} defaultOpen={false}>
      <ul class="lista">
        {#each data.containers as c (c.nome)}
          <li>{c.nome} <span class="muted">· {tamanho(c.tamanho)}</span></li>
        {/each}
      </ul>
      </Collapsible>
    {/if}
    <div class="row">
      <button class="vl-btn vl-btn-sm" disabled={loading} on:click={load}><RefreshCw size={14} /> Atualizar</button>
    </div>
  {/if}
</div>

<style>
  .lista { margin: 0; padding-left: 1.2rem; display: flex; flex-direction: column; gap: 4px; overflow-wrap: anywhere; }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
</style>
