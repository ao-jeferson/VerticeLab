<script>
  // Bloco de Configurações: cartão com ícone, título e uma frase de apoio. Use em toda seção, para
  // que todas tenham o mesmo padrão. O conteúdo vai no slot.
  export let title = '';
  export let hint = '';
  export let id = '';
</script>

<section class="block vl-glass" aria-labelledby={id || undefined}>
  <header>
    <h3 id={id || undefined}><slot name="icon" />{title}</h3>
    {#if hint}<p class="hint">{hint}</p>{/if}
  </header>
  <div class="body">
    <slot />
  </div>
</section>

<style>
  .block { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  header { display: flex; flex-direction: column; gap: 4px; }
  h3 { margin: 0; display: flex; align-items: center; gap: 8px; font-size: 15px; font-weight: 600; }
  .hint { margin: 0; font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .body { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
</style>
