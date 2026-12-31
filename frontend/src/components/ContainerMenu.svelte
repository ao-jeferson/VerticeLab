<script>
  // [C20] Menu de três pontos do container/app: Detalhes e controles e
  // Ocultar/Mostrar container (persistência/chip/desfazer são do [C16], na tela dona).
  import { Eye, EyeOff, MoreVertical, SlidersHorizontal } from 'lucide-svelte';
  import { containerMenuItems } from '../lib/container-menu.js';
  import { t } from '../lib/i18n.js';
  export let name;
  export let hidden = false;
  export let onDetails = null;
  export let onToggleHidden = null;
  let open = false;
  let root;
  $: items = containerMenuItems({ hidden, canToggleHidden: !!onToggleHidden });
  function choose(id) {
    open = false;
    if (id === 'details') onDetails?.();
    if (id === 'toggle-hidden') onToggleHidden?.();
  }
</script>

<span class="menu-wrap" bind:this={root}>
  <button type="button" class="more" aria-haspopup="menu" aria-expanded={open}
    aria-label={`${$t('grid.menuOf')} ${name}`} title={$t('grid.menuOf')}
    on:click|stopPropagation={() => (open = !open)}><MoreVertical size={16} /></button>
  {#if open}
    <span class="menu vl-overlay" role="menu" aria-label={`${$t('grid.menuOf')} ${name}`}>
      {#each items as item (item.id)}
        <button type="button" role="menuitem" on:click|stopPropagation={() => choose(item.id)}>
          {#if item.id === 'details'}<SlidersHorizontal size={15} />
          {:else if hidden}<Eye size={15} />{:else}<EyeOff size={15} />{/if}
          {$t(item.labelKey)}
        </button>
      {/each}
    </span>
  {/if}
</span>
<svelte:window
  on:click={(e) => { if (open && root && !root.contains(e.target)) open = false; }}
  on:keydown={(e) => { if (e.key === 'Escape') open = false; }} />

<style>
  .menu-wrap { position: relative; display: inline-grid; flex: none; }
  .more { display: grid; place-items: center; width: 34px; height: 34px; border: 0; border-radius: 9px; background: none; color: var(--vl-text-muted); cursor: pointer; }
  .more:hover, .more:focus-visible { background: var(--vl-surface-hover); color: var(--vl-text); }
  .more:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: -2px; }
  :global(.mobile-shell) .more { width: 44px; height: 44px; }
  .menu { position: absolute; top: calc(100% + 4px); right: 0; z-index: 60; display: flex; flex-direction: column; min-width: 210px; padding: 6px; border-radius: 12px; }
  .menu button { display: flex; align-items: center; gap: 9px; min-height: 40px; padding: 9px 10px; border: 0; border-radius: 8px; background: none; color: var(--vl-text); font: inherit; font-size: 13px; text-align: left; white-space: nowrap; cursor: pointer; }
  .menu button:hover, .menu button:focus-visible { background: var(--vl-surface-hover); }
  :global(.mobile-shell) .menu button { min-height: 44px; }
</style>
