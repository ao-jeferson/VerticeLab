<script>
  import { onDestroy } from 'svelte';
  import { StickyNote } from 'lucide-svelte';
  import { openNote } from '../../lib/notes.js';
  import { t } from '../../lib/i18n.js';
  export let widget;

  const MAX_TITLE = 60; // os dois limites são os de app/home_widgets.py
  const MAX_TEXT = 20000;
  const note = openNote(widget);
  $: note.sync(widget);

  $: label = $note.status === 'saved' && !$note.text ? ''
    : $t({ saved: 'hm.w.notes.saved', dirty: 'hm.w.notes.saving', saving: 'hm.w.notes.saving', error: 'hm.w.notes.notSaved', conflict: 'hm.w.notes.notSaved' }[$note.status]);

  // Sair da tela ou fechar a aba não espera a pausa da digitação.
  const flush = () => { if ($note.status === 'dirty') note.flush(); };
  const onVisibility = () => { if (document.visibilityState === 'hidden') flush(); };
  onDestroy(flush);
</script>

<svelte:document on:visibilitychange={onVisibility} />

<section class="widget vl-glass" aria-label={$note.title || $t('hm.wd.kind.notes')}>
  <header>
    <StickyNote size={15} />
    <input aria-label={$t('hm.w.notes.titleAria')} placeholder={$t('hm.wd.kind.notes')} maxlength={MAX_TITLE} value={$note.title} on:input={(e) => note.edit({ title: e.target.value })} on:blur={flush} />
    <small class:bad={$note.status === 'error' || $note.status === 'conflict'} role="status">{label}</small>
  </header>
  <textarea class="vl-input" aria-label={$t('hm.w.notes.textAria')} placeholder={$t('hm.w.notes.textPlaceholder')} maxlength={MAX_TEXT} value={$note.text} on:input={(e) => note.edit({ text: e.target.value })} on:blur={flush}></textarea>
  {#if $note.status === 'conflict'}
    <div class="problem" role="alert">
      <p>{$t('hm.w.notes.conflict')}</p>
      <blockquote>{$note.theirs.text || $t('hm.w.notes.empty')}</blockquote>
      <div>
        <button type="button" class="vl-btn vl-btn-sm" on:click={note.keepMine}>{$t('hm.w.notes.keepMine')}</button>
        <button type="button" class="vl-btn vl-btn-sm" on:click={note.useTheirs}>{$t('hm.w.notes.useTheirs')}</button>
      </div>
    </div>
  {:else if $note.status === 'error'}
    <div class="problem" role="alert">
      <p>{$note.error}</p>
      <button type="button" class="vl-btn vl-btn-sm" on:click={note.flush}>{$t('common.retry')}</button>
    </div>
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 10px; }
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
