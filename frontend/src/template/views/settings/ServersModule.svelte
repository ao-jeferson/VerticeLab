<script>
  import { onMount } from 'svelte';
  import { Network, Plus, Trash2, RefreshCw } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';

  let servers = null;
  let loading = true;
  let failure = '';
  let name = '';
  let address = '';
  let busy = '';
  let error = '';
  let info = '';

  async function load() {
    loading = true;
    failure = '';
    try { servers = (await api('/api/servidores')).servers; }
    catch (e) { failure = e.message; }
    finally { loading = false; }
  }

  async function add() {
    busy = 'add'; error = ''; info = '';
    try {
      await apiPost('/api/servidores', { name, address });
      info = `${name.trim()} cadastrado. O estado aparece na lista em alguns segundos.`;
      name = ''; address = '';
      await load();
    } catch (e) { error = e.message; }
    finally { busy = ''; }
  }

  async function remove(server) {
    busy = server.id; error = ''; info = '';
    try {
      await apiPost(`/api/servidores/${encodeURIComponent(server.id)}`, undefined, 'DELETE');
      info = `${server.name} saiu do Komodo. Os containers e as pastas dele não foram tocados.`;
      await load();
    } catch (e) { error = e.message; }
    finally { busy = ''; }
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><Network size={16} /> Servidores do Komodo</h3></div>
  <p class="muted">Outros servidores com o periphery do Komodo. Eles precisam usar a mesma passkey do Komodo Core. Um app escolhe o servidor ao ser publicado na Loja, e só na criação.</p>
  {#if loading && !servers}
    <Loading text="Lendo os servidores…" />
  {:else if failure && !servers}
    <p class="msg-error" role="alert">{failure}</p>
    <div class="row"><button class="vl-btn vl-btn-sm" on:click={load}><RefreshCw size={14} /> Tentar de novo</button></div>
  {:else if servers}
    {#if error}<p class="msg-error" role="alert">{error}</p>{/if}
    {#if info}<p class="muted">{info}</p>{/if}
    <ul class="lista">
      {#each servers as s (s.id)}
        <li class="item">
          <span><strong>{s.name}</strong>{s.local ? ' (este host)' : ''} <small class="muted">{s.address} · {s.state || 'sem estado'} · {s.apps?.length ?? 0} app(s){s.apps?.length ? ': ' + s.apps.join(', ') : ''}{s.stats ? ` · CPU ${s.stats.cpu_perc.toFixed(0)}% · RAM ${s.stats.mem_used_gb.toFixed(1)}/${s.stats.mem_total_gb.toFixed(1)} GB · disco ${s.stats.disk_used_gb.toFixed(0)}/${s.stats.disk_total_gb.toFixed(0)} GB` : ''}</small></span>
          {#if !s.local}
            <button class="vl-btn vl-btn-sm" disabled={!!busy} on:click={() => remove(s)}><Trash2 size={14} /> Remover</button>
          {/if}
        </li>
      {/each}
    </ul>
    <form class="row" on:submit|preventDefault={add}>
      <input class="vl-input" placeholder="Nome" aria-label="Nome do servidor" bind:value={name} required maxlength="40" />
      <input class="vl-input" placeholder="https://192.168.1.20:8120" aria-label="Endereço do periphery" bind:value={address} required autocapitalize="none" autocomplete="off" spellcheck="false" />
      <button class="vl-btn" type="submit" disabled={!!busy}><Plus size={14} /> Cadastrar</button>
    </form>
  {/if}
</div>

<style>
  .lista { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 6px; overflow-wrap: anywhere; }
  .item { display: flex; gap: 8px; justify-content: space-between; align-items: center; flex-wrap: wrap; }
  .muted { font-size: 13px; color: var(--vl-text-muted); margin: 0; }
  .msg-error { color: var(--vl-red, #c00); overflow-wrap: anywhere; margin: 0; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
</style>
