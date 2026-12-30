<script>
  // Servidores do Komodo na Operação: só leitura e só para administrador.
  // Com um servidor só (o deste host), o componente não aparece. Se o Komodo não responder, também não aparece.
  import { onMount } from 'svelte';
  import { api } from '../lib/api.js';
  import { me } from '../lib/live.js';

  let servers = [];
  let filter = 'todos';
  let loaded = false;

  onMount(load);

  async function load() {
    try {
      servers = (await api('/api/servidores/resumo')).servers ?? [];
    } catch {
      servers = [];
    } finally {
      loaded = true;
    }
  }

  $: admin = $me.data?.role === 'admin';
  $: visible = filter === 'todos' ? servers : servers.filter((s) => s.id === filter);
  $: show = admin && loaded && servers.length > 1;
  const gb = (v) => (v == null ? '—' : `${v.toFixed(1)} GB`);
  const pct = (v) => (v == null ? '—' : `${Math.round(v)}%`);
</script>

{#if show}
  <section class="servers-overview" aria-labelledby="servers-title">
    <div class="head">
      <h2 id="servers-title">Servidores</h2>
      <label>
        <span class="muted">Filtrar por servidor</span>
        <select bind:value={filter}>
          <option value="todos">Todos ({servers.length})</option>
          {#each servers as s (s.id)}
            <option value={s.id}>{s.name}{s.local ? ' (este)' : ''}</option>
          {/each}
        </select>
      </label>
    </div>
    <ul>
      {#each visible as s (s.id)}
        <li class:offline={!s.online}>
          <strong>{s.name}{s.local ? ' (este)' : ''}</strong>
          {#if s.online}
            <span class="badge ok">No ar</span>
            <span>CPU {pct(s.cpu_perc)}</span>
            <span>Memória {gb(s.mem_used_gb)} de {gb(s.mem_total_gb)}</span>
          {:else}
            <span class="badge down">Fora do ar</span>
            <span class="muted">sem leitura de uso</span>
          {/if}
          <span>Containers {s.containers ? `${s.containers.running} de ${s.containers.total} rodando` : '—'}</span>
          <span>{s.apps === 1 ? '1 app' : `${s.apps} apps`}</span>
        </li>
      {/each}
    </ul>
  </section>
{/if}

<style>
  .servers-overview { margin-bottom: 1rem; }
  .head { display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; }
  h2 { font-size: 1.05rem; margin: 0.25rem 0; }
  label { display: flex; flex-direction: column; gap: 0.2rem; font-size: 0.85rem; }
  ul { list-style: none; padding: 0; margin: 0.5rem 0 0; display: grid; gap: 0.4rem; }
  li { display: flex; flex-wrap: wrap; gap: 0.4rem 1rem; align-items: center; padding: 0.6rem 0.8rem; border-radius: 10px; background: var(--vl-surface, rgba(255, 255, 255, 0.06)); }
  li.offline { opacity: 0.85; }
  .badge { font-size: 0.78rem; padding: 0.1rem 0.5rem; border-radius: 999px; }
  .badge.ok { background: #1f6f43; color: #fff; }
  .badge.down { background: #8a2f2f; color: #fff; }
  .muted { opacity: 0.75; }
</style>
