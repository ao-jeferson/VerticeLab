<script>
  // Copiar o log do detalhe: botão principal copia o que está na tela, na hora do clique;
  // os tamanhos buscam na API, mas a cópia nasce no clique (copyTextDeferred).
  // Usa o texto filtrado quando há filtro.
  import { Check, Copy } from 'lucide-svelte';
  import { copyText, copyTextDeferred } from '../../lib/clipboard.js';
  import { COPY_SIZES, logTextFor } from '../../lib/log-copy.js';
  export let name;
  export let query = '';
  // Texto do log já visível no detalhe, para copiar sem esperar a API.
  export let visibleText = '';

  let busy = '';
  let copied = '';
  let error = '';
  let timer;

  function done(id) {
    copied = id;
    clearTimeout(timer);
    timer = setTimeout(() => { copied = ''; }, 1600);
  }

  async function copyVisible() {
    error = ''; copied = '';
    if (!visibleText) { error = 'Nenhuma linha para copiar.'; return; }
    if (!(await copyText(visibleText))) { error = 'O navegador não deixou copiar.'; return; }
    done('visivel');
  }

  async function copy(size) {
    busy = String(size); error = ''; copied = '';
    try {
      const textPromise = logTextFor(name, size, query).then((text) => {
        if (!text) throw new Error('Nenhuma linha para copiar.');
        return text;
      });
      if (!(await copyTextDeferred(textPromise))) { error = 'O navegador não deixou copiar.'; return; }
      done(String(size));
    } catch (e) {
      error = e.message === 'Nenhuma linha para copiar.' ? e.message : `Não foi possível copiar: ${e.message}`;
    } finally {
      busy = '';
    }
  }
</script>

<div class="copy" role="group" aria-label="Copiar log">
  <button type="button" class="vl-btn vl-btn-sm" disabled={!visibleText || busy !== ''} on:click={copyVisible}>
    {#if copied === 'visivel'}<Check size={14} /> Copiado{:else}<Copy size={14} /> Copiar log{/if}
  </button>
  <span class="label">Ou copiar{query.trim() ? ' (filtrado)' : ''}:</span>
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
  @media (pointer: coarse) {
    .copy button { min-height: 44px; }
  }
</style>
