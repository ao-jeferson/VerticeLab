<script>
  // Marcar e excluir em uma lista: os marcados ou, sem nenhum marcado, todos.
  import { Trash2 } from 'lucide-svelte';

  export let ids = [];
  export let selected = [];
  export let busy = false;
  export let onDelete = () => {}; // (ids marcados), ou null para todos

  $: marked = ids.filter((id) => selected.includes(id));
  $: every = ids.length > 0 && marked.length === ids.length;
</script>

<div class="bar">
  <label><input type="checkbox" checked={every} indeterminate={marked.length > 0 && !every} disabled={busy} on:change={() => (selected = every ? [] : [...ids])} /> Marcar todos</label>
  <button type="button" class="vl-btn vl-btn-sm" disabled={busy} on:click={() => onDelete(marked.length ? marked : null)}><Trash2 size={14} /> {marked.length ? `Excluir marcados (${marked.length})` : 'Excluir todos'}</button>
</div>

<style>
  .bar { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px; }
  label { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--vl-text-muted); }
</style>
