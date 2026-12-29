<script>
  // Cabeçalho de coluna ordenável. Use em <th> de qualquer tabela; o estado fica com quem usa (sort).
  import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-svelte';
  import { nextSort } from '../lib/sort.js';

  export let label = '';
  export let key = '';
  export let sort = null; // { key, dir } da tabela
  export let first = 'asc'; // sentido do primeiro clique: datas e tamanhos costumam começar em 'desc'
  export let onSort = (next) => {};

  $: active = sort?.key === key;
</script>

<th aria-sort={active ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}>
  <button type="button" class="sort-btn" class:active on:click={() => onSort(nextSort(sort, key, first))}>
    {label}
    {#if active && sort.dir === 'asc'}<ArrowUp size={13} />{:else if active}<ArrowDown size={13} />{:else}<ArrowUpDown size={13} class="idle" />{/if}
  </button>
</th>

<style>
  th { white-space: nowrap; }
  .sort-btn { display: inline-flex; align-items: center; gap: 4px; padding: 0; border: 0; background: none; color: inherit; font: inherit; cursor: pointer; }
  .sort-btn:hover, .sort-btn:focus-visible { color: var(--vl-accent-text); }
  .sort-btn :global(.idle) { opacity: 0.35; }
  .sort-btn.active { color: var(--vl-accent-text); }
</style>
