<script>
  import { onMount } from 'svelte';
  import { ShieldCheck, RefreshCw } from 'lucide-svelte';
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
  <div class="panel-head"><h3><ShieldCheck size={16} /> Conferência de arquivos</h3></div>
  <p class="muted">Só leitura: nada aqui muda permissão ou dono.</p>
  {#if loading && !data}
    <Loading text="Conferindo…" />
  {:else if failure && !data}
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn" on:click={load}>Tentar de novo</button></div>
  {:else if data}
    {#if data.ok}
      <p>Tudo certo nas conferências.</p>
    {:else}
      {#if !data.env.ok}
        <p class="msg-warn">{data.env.caminho}: {data.env.aviso}{data.env.modo ? ` (modo ${data.env.modo})` : ''}.</p>
      {/if}
      {#if data.gravaveis_por_todos.length}
        <p class="msg-warn">Gravável por qualquer usuário:</p>
        <ul class="lista">
          {#each data.gravaveis_por_todos as caminho (caminho)}<li><code>{caminho}</code></li>{/each}
        </ul>
      {/if}
    {/if}
    <div class="row">
      <button class="vl-btn vl-btn-sm" disabled={loading} on:click={load}><RefreshCw size={14} /> Conferir de novo</button>
    </div>
  {/if}
</div>

<style>
  .lista { margin: 0; padding-left: 1.2rem; display: flex; flex-direction: column; gap: 4px; overflow-wrap: anywhere; }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; }
  .msg-warn { color: var(--vl-amber); overflow-wrap: anywhere; margin: 0; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
</style>
