<script>
  // Lista de linhas do formulário de instalação (variáveis, portas, pastas): título, linhas e um botão de incluir.
  import { Plus, X } from 'lucide-svelte';
  export let title;
  export let hint = '';
  export let add; // texto do botão
  export let rows; // vinculada com bind:
  export let blank; // linha nova

  const insert = () => (rows = [...rows, { ...blank }]);
  const remove = (i) => (rows = rows.filter((_, n) => n !== i));
</script>

<div class="rows" role="group" aria-label={title}>
  <strong>{title}</strong>
  {#if hint}<p>{hint}</p>{/if}
  {#each rows as row, i}
    <div class="row">
      <div class="cells"><slot {row} {i} /></div>
      <button class="vl-btn vl-btn-sm" type="button" aria-label={`Remover linha ${i + 1} de ${title}`} title="Remover" on:click={() => remove(i)}><X size={14} /></button>
    </div>
  {/each}
  <div><button class="vl-btn vl-btn-sm" type="button" on:click={insert}><Plus size={13} /> {add}</button></div>
</div>

<style>
  .rows { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
  strong { font-size: 13px; }
  p { margin: 0; font-size: 12.5px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .row { display: flex; align-items: flex-start; gap: 8px; padding: 8px; border-radius: 10px; border: 1px solid var(--vl-border); background: var(--vl-inset); }
  .cells { flex: 1; min-width: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .cells :global(.vl-input) { flex: 1 1 130px; min-width: 0; width: auto; }
  .rows .cells :global(label) { display: flex; flex-direction: row; align-items: center; gap: 6px; font-size: 12.5px; }
</style>
