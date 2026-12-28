<script>
  // Botões de copiar o log: completo, últimas 100, 500 e 1000 linhas. Usa o texto filtrado quando há filtro.
  import { Check, Copy } from 'lucide-svelte';
  import { copyText } from '../../lib/clipboard.js';
  import { COPY_SIZES, logTextFor } from '../../lib/log-copy.js';
  export let name;
  export let query = '';

  let busy = '';
  let copied = '';
  let error = '';
  let timer;

  async function copy(size) {
    busy = String(size); error = ''; copied = '';
    try {
      const text = await logTextFor(name, size, query);
      if (!text) { error = 'Nenhuma linha para copiar.'; return; }
      if (!(await copyText(text))) { error = 'O navegador não deixou copiar.'; return; }
      copied = String(size);
      clearTimeout(timer);
      timer = setTimeout(() => { copied = ''; }, 1600);
    } catch (e) {
      error = `Não foi possível copiar: ${e.message}`;
    } finally {
      busy = '';
    }
  }
</script>

<div class="copy" role="group" aria-label="Copiar log">
  <span class="label">Copiar{query.trim() ? ' (filtrado)' : ''}:</span>
  {#each COPY_SIZES as s}
    <button type="button" class="vl-btn vl-btn-sm" disabled={busy !== ''} on:click={() => copy(s.id)}>
      {#if copied === String(s.id)}<Check size={14} /> Copiado{:else}<Copy size={14} /> {s.label}{/if}
    </button>
  {/each}
  {#if error}<span class="error" role="alert">{error}</span>{/if}
</div>

<style>
  .copy { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .label { font-size: 13px; color: var(--vl-text-muted); }
  .error { font-size: 13px; color: var(--vl-red); }
</style>
