<script>
  import { onDestroy } from 'svelte';
  import { StickyNote } from 'lucide-svelte';
  import { openNote } from '../../lib/notes.js';
  export let widget;

  const MAX_TITLE = 60; // os dois limites são os de app/home_widgets.py
  const MAX_TEXT = 20000;
  const note = openNote(widget);
  $: note.sync(widget);

  const LABELS = { saved: 'Salvo', dirty: 'Salvando…', saving: 'Salvando…', error: 'Não salvo', conflict: 'Não salvo' };
  $: label = $note.status === 'saved' && !$note.text ? '' : LABELS[$note.status];

  // Sair da tela ou fechar a aba não espera a pausa da digitação.
  const flush = () => { if ($note.status === 'dirty') note.flush(); };
  const onVisibility = () => { if (document.visibilityState === 'hidden') flush(); };
  onDestroy(flush);
</script>

<svelte:document on:visibilitychange={onVisibility} />

<section class="widget vl-glass" aria-label={$note.title || 'Bloco de notas'}>
  <header>
    <StickyNote size={15} />
    <input aria-label="Título da nota" placeholder="Bloco de notas" maxlength={MAX_TITLE} value={$note.title} on:input={(e) => note.edit({ title: e.target.value })} on:blur={flush} />
    <small class:bad={label === 'Não salvo'} role="status">{label}</small>
  </header>
  <textarea class="vl-input" aria-label="Texto da nota" placeholder="Escreva aqui. Salva sozinho." maxlength={MAX_TEXT} value={$note.text} on:input={(e) => note.edit({ text: e.target.value })} on:blur={flush}></textarea>
  {#if $note.status === 'conflict'}
    <div class="problem" role="alert">
      <p>Esta nota mudou em outro aparelho. A versão de lá:</p>
      <blockquote>{$note.theirs.text || '(vazia)'}</blockquote>
      <div>
        <button type="button" class="vl-btn vl-btn-sm" on:click={note.keepMine}>Manter a minha</button>
        <button type="button" class="vl-btn vl-btn-sm" on:click={note.useTheirs}>Usar a de lá</button>
      </div>
    </div>
  {:else if $note.status === 'error'}
    <div class="problem" role="alert">
      <p>{$note.error}</p>
      <button type="button" class="vl-btn vl-btn-sm" on:click={note.flush}>Tentar de novo</button>
    </div>
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 14px; }
  header { display: flex; align-items: center; gap: 8px; }
  header input { flex: 1; min-width: 0; padding: 2px 0; border: 0; border-bottom: 1px solid transparent; background: none; color: var(--vl-text); font: inherit; font-size: 14px; font-weight: 600; outline: none; }
  header input::placeholder { color: var(--vl-text); opacity: 1; }
  header input:focus { border-bottom-color: var(--vl-accent); }
  small { flex: none; font-size: 12px; color: var(--vl-text-muted); }
  .bad, .problem p { color: var(--vl-red); }
  textarea { flex: 1; min-height: 130px; max-height: 360px; resize: vertical; font-family: inherit; line-height: 1.5; field-sizing: content; }
  .problem { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; font-size: 13px; }
  .problem p { margin: 0; }
  .problem div { display: flex; flex-wrap: wrap; gap: 8px; }
  blockquote { width: 100%; max-height: 120px; margin: 0; padding: 8px 10px; overflow: auto; border-radius: 8px; background: var(--vl-inset); white-space: pre-wrap; overflow-wrap: anywhere; }
  /* Abaixo de 16px o iPhone aproxima a tela ao tocar no campo. */
  :global(.mobile-shell) header input, :global(.mobile-shell) textarea { font-size: 16px; }
</style>
