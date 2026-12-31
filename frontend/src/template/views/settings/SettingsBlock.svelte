<script>
  // Bloco de Configurações: cartão com ícone, título e uma frase de apoio. Use em toda seção, para
  // que todas tenham o mesmo padrão. Com collapseId, o bloco recolhe/expande e lembra neste aparelho.
  import Collapsible from '../../../components/Collapsible.svelte';
  export let title = '';
  export let hint = '';
  export let id = '';
  export let collapseId = '';
  export let defaultOpen = true;
</script>

<section class="block vl-glass" aria-labelledby={id || undefined}>
  {#if collapseId}
    <Collapsible id={collapseId} {title} {hint} {defaultOpen}>
      <slot name="icon" slot="icon" />
      <slot />
    </Collapsible>
  {:else}
    <header>
      <h3 id={id || undefined}><slot name="icon" />{title}</h3>
      {#if hint}<p class="hint">{hint}</p>{/if}
    </header>
    <div class="body"><slot /></div>
  {/if}
</section>

<style>
  .block { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  header { display: flex; flex-direction: column; gap: 4px; }
  h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; font-weight: 600; }
  .hint { margin: 0; font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .body { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
</style>
