<script>
  // Feedback curto (link copiado, falha ao copiar): sólido, acima da barra
  // inferior no celular e dispensável. Quem dispara é lib/toast.js.
  import { Check, TriangleAlert, X } from 'lucide-svelte';
  import { dismissToast, toasts } from '../lib/toast.js';
  import { t } from '../lib/i18n.js';
</script>

{#if $toasts.length}
  <div class="toasts" aria-live="polite">
    {#each $toasts as toast (toast.id)}
      <div class="toast" class:error={toast.tone === 'error'} role="status">
        {#if toast.tone === 'error'}<TriangleAlert size={16} />{:else}<Check size={16} />{/if}
        <span>{toast.text}</span>
        <button type="button" aria-label={$t('toast.dismiss')} on:click={() => dismissToast(toast.id)}><X size={15} /></button>
      </div>
    {/each}
  </div>
{/if}

<style>
  .toasts {
    position: fixed; left: 50%; transform: translateX(-50%);
    bottom: calc(84px + env(safe-area-inset-bottom, 0px));
    z-index: 120; display: flex; flex-direction: column; align-items: center; gap: 8px;
    width: calc(100% - 24px); max-width: 520px; pointer-events: none;
  }
  .toast {
    pointer-events: auto; display: flex; align-items: center; gap: 10px;
    max-width: 100%; min-height: 44px; padding: 8px 8px 8px 14px;
    border: 1px solid var(--vl-border-strong, var(--vl-border)); border-radius: 10px;
    background: var(--vl-surface-solid, var(--vl-surface)); color: var(--vl-text);
    box-shadow: var(--vl-shadow); font-size: 14px;
  }
  .toast span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .toast.error { border-color: var(--vl-red); color: var(--vl-red); }
  .toast button {
    width: 36px; height: 36px; display: grid; place-items: center; flex: none;
    border: 0; background: transparent; color: var(--vl-text-muted); cursor: pointer;
  }
  @media (min-width: 769px) {
    .toasts { bottom: calc(20px + env(safe-area-inset-bottom, 0px)); }
  }
</style>
