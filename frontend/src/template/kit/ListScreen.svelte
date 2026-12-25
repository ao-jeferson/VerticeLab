<script>
  // Tela genérica de lista: busca, filtro por estado e contagem, com dados reais.
  import { containers } from '../../lib/live.js';
  import Loading from '../../components/Loading.svelte';

  let query = '';
  let onlyStopped = false;
  $: rows = $containers.data?.containers ?? [];
  $: shown = rows.filter((r) => r.name.toLowerCase().includes(query.trim().toLowerCase()) && (!onlyStopped || r.status !== 'running'));
</script>

<div class="screen">
  <header>
    <h2>Containers</h2>
    <p>{shown.length} de {rows.length}</p>
  </header>
  <div class="filters">
    <input class="vl-input" type="search" placeholder="Filtrar por nome" aria-label="Filtrar por nome" bind:value={query} />
    <label class="vl-switch"><input type="checkbox" bind:checked={onlyStopped} /> Só parados</label>
  </div>
  {#if $containers.loading}
    <Loading text="Carregando containers…" />
  {:else if $containers.error}
    <div class="vl-alert vl-alert-red" role="alert"><strong>Não foi possível listar.</strong> {$containers.error}</div>
  {:else if !shown.length}
    <div class="vl-empty"><strong>Nenhum container encontrado</strong><p>Mude o filtro ou publique um app pela Loja.</p></div>
  {:else}
    <div class="vl-table-wrap">
      <table class="vl-table">
        <thead><tr><th>Container</th><th>Projeto</th><th>Estado</th></tr></thead>
        <tbody>
          {#each shown as row (row.name)}
            <tr>
              <td><strong>{row.name}</strong></td>
              <td>{row.project || '—'}</td>
              <td><span class="vl-badge" class:vl-badge-green={row.status === 'running'} class:vl-badge-red={row.status !== 'running'}>{row.status}</span></td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</div>

<style>
  .screen { display: flex; flex-direction: column; gap: 14px; }
  header { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
  h2, p { margin: 0; }
  h2 { font-size: 18px; }
  header p { font-size: 13px; color: var(--vl-text-muted); }
  .filters { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
  .filters .vl-input { flex: 1 1 200px; }
</style>
