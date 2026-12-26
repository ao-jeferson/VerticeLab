<script>
  export let value;
  const OPTIONS = [['24h', '24 horas'], ['7d', '7 dias']];
</script>

<div class="toggle" role="group" aria-label="Período">
  {#each OPTIONS as [id, label]}
    <button type="button" class:active={value === id} aria-pressed={value === id} on:click={() => (value = id)}>{label}</button>
  {/each}
</div>

<style>
  .toggle { display: inline-flex; gap: 2px; padding: 3px; border: 1px solid var(--vl-border); border-radius: 10px; background: linear-gradient(var(--vl-inset), var(--vl-inset)), var(--vl-surface); }
  button { padding: 6px 14px; border: 0; border-radius: 8px; background: none; color: var(--vl-text-muted); font: inherit; font-size: 13px; cursor: pointer; }
  button:hover { color: var(--vl-text); }
  button.active { background: var(--vl-accent-soft); color: var(--vl-accent-text); font-weight: 600; }
  button:focus-visible { outline: 2px solid var(--vl-accent); }
</style>
