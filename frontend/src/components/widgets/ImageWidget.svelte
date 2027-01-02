<script>
  // Uma imagem por endereço https, com legenda opcional. O navegador carrega a imagem direto do site, sem script.
  export let widget;
  import { t } from '../../lib/i18n.js';
</script>

<section class="widget vl-glass">
  <img src={widget.url} alt={widget.title || $t('hm.w.image.alt')} loading="lazy" referrerpolicy="no-referrer" />
  {#if widget.title}<small>{widget.title}</small>{/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 8px; min-width: 0; padding: 12px; border-radius: 10px; overflow: hidden; }
  img { display: block; width: 100%; max-height: 320px; object-fit: cover; border-radius: 10px; }
  small { font-size: 12px; color: var(--vl-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
