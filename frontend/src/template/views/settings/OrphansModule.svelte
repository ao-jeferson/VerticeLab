<script>
  import { onMount } from 'svelte';
  import { FolderSearch, RefreshCw } from 'lucide-svelte';
  import { api } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';

  let data = null;
  let loading = true;
  let failure = '';

  async function load() {
    loading = true;
    failure = '';
    try { data = await api('/api/host/arquivos-orfaos'); }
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
  <div class="panel-head"><h3><FolderSearch size={16} /> Restos de apps removidos</h3></div>
  <p class="muted">Só lista: nada aqui é apagado. Confira antes de remover qualquer pasta.</p>
  {#if loading && !data}
    <Loading text="Lendo as pastas…" />
  {:else if failure && !data}
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={load}>Tentar de novo</button></div>
  {:else if data}
    {#if data.itens.length}
      <p>{data.itens.length} pasta{data.itens.length === 1 ? '' : 's'} sem app instalado · {tamanho(data.total)}</p>
      <ul class="lista">
        {#each data.itens as item (item.pasta)}
          <li>
            <code>{item.pasta}</code>
            <span class="muted"> · {item.tipo === 'compose' ? 'compose e .env' : 'dados'} · {tamanho(item.tamanho)}</span>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="muted">Nenhum resto encontrado.</p>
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
