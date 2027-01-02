<script>
  import { t } from '../../lib/i18n.js';
  export let value;
  const OPTIONS = [['24h', 'hi.hours24'], ['7d', 'hi.days7']];
</script>

<div class="toggle" role="group" aria-label={$t('hi.period')}>
  {#each OPTIONS as [id, labelKey]}
    <button type="button" class:active={value === id} aria-pressed={value === id} on:click={() => (value = id)}>{$t(labelKey)}</button>
  {/each}
</div>

<style>
  .toggle { display: inline-flex; gap: 2px; padding: 3px; border: 1px solid var(--vl-border); border-radius: 10px; background: linear-gradient(var(--vl-inset), var(--vl-inset)), var(--vl-surface); }
  button { padding: 6px 14px; border: 0; border-radius: 8px; background: none; color: var(--vl-text-muted); font: inherit; font-size: 13px; cursor: pointer; }
  button:hover { color: var(--vl-text); }
  button.active { background: var(--vl-accent-soft); color: var(--vl-accent-text); font-weight: 600; }
  button:focus-visible { outline: 2px solid var(--vl-accent); }
</style>
