<script>
  // Diferença entre dois docker-compose.yml. O sinal acompanha a cor, para não depender dela.
  import { diffLines } from '../lib/versions.js';
  import { t } from '../lib/i18n.js';
  export let diff = '';
  $: lines = diffLines(diff);
</script>

{#if lines.length}
  <!-- svelte-ignore a11y-no-noninteractive-tabindex -->
  <pre tabindex="0" aria-label={$t('st.diff.aria')}>{#each lines as l}<span class={l.kind}>{l.text || ' '}</span>{/each}</pre>
{:else}
  <p>{$t('st.diff.none')}</p>
{/if}

<style>
  pre { margin: 0; max-height: 300px; overflow: auto; padding: 8px 0; border-radius: 8px; border: 1px solid var(--vl-border); background: var(--vl-inset); font-size: 12px; line-height: 1.5; }
  span { display: block; width: max-content; min-width: 100%; box-sizing: border-box; padding: 0 10px; white-space: pre; }
  .add { background: var(--vl-green-soft); color: var(--vl-green); }
  .del { background: var(--vl-red-soft); color: var(--vl-red); }
  .gap { color: var(--vl-text-muted); }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
