<script>
  // Seção recolhível padrão do painel: cabeçalho clicável com chevron, estado lembrado
  // neste aparelho e conteúdo preservado no DOM (formulário não perde o que foi digitado).
  // forceOpen: alerta/ação crítica nunca fica escondido atrás do recolhido.
  import { ChevronRight } from 'lucide-svelte';
  import { prefs, toggleSection } from '../lib/prefs.js';
  import { sectionOpen } from '../lib/collapse.js';
  import { t } from '../lib/i18n.js';

  export let id;
  export let title = '';
  export let hint = '';
  export let defaultOpen = true;
  export let forceOpen = false;
  export let badge = '';

  $: open = forceOpen || sectionOpen($prefs.collapsedSections, id, defaultOpen);
  $: regionId = `collapsible-${id}`;
</script>

<div class="collapsible">
  <h3 class="head">
    <button
      type="button"
      class="toggle"
      aria-expanded={open}
      aria-controls={regionId}
      aria-label={`${open ? $t('grid.collapse') : $t('grid.expand')}: ${title}`}
      disabled={forceOpen}
      on:click={() => toggleSection(id, defaultOpen)}
    >
      <span class="chevron" class:open><ChevronRight size={16} /></span>
      <slot name="icon" />
      <span class="title">{title}</span>
      {#if badge}<span class="badge">{badge}</span>{/if}
    </button>
    <slot name="actions" />
  </h3>
  {#if hint}<p class="hint">{hint}</p>{/if}
  <div class="body" id={regionId} hidden={!open}>
    <slot />
  </div>
</div>

<style>
  .collapsible { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
  .head { margin: 0; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  .toggle {
    display: inline-flex; align-items: center; gap: 7px; flex: 1 1 auto; min-width: 0;
    padding: 4px 2px; border: 0; background: none; color: inherit; font: inherit;
    font-size: 15px; font-weight: 600; text-align: left; cursor: pointer; min-height: 44px;
  }
  .toggle:disabled { cursor: default; opacity: 1; }
  .toggle:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: 2px; border-radius: 8px; }
  .title { overflow-wrap: anywhere; }
  .badge { font-size: 12px; font-weight: 600; color: var(--vl-text-muted); }
  .chevron { display: flex; flex: none; transition: transform 0.15s ease; color: var(--vl-text-muted); }
  .chevron.open { transform: rotate(90deg); }
  .hint { margin: 0; font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .body { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .body[hidden] { display: none; }
</style>
