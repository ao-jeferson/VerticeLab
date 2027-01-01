<script>
  // [C20][C21] Menu de três pontos do container/app: abrir em nova aba,
  // abrir no painel/detalhes, copiar endereço, abrir como janela/pop-up e
  // Ocultar/Mostrar (persistência/chip/desfazer são do [C16], na tela dona).
  import { Check, Copy, ExternalLink, Eye, EyeOff, FolderInput, MoreVertical, PictureInPicture2, Pin, PinOff, SlidersHorizontal } from 'lucide-svelte';
  import { containerMenuItems } from '../lib/container-menu.js';
  import { copyText } from '../lib/clipboard.js';
  import { t } from '../lib/i18n.js';
  export let name;
  export let hidden = false;
  export let url = '';
  export let canOpen = false;
  export let onDetails = null;
  export let onToggleHidden = null;
  export let onOpenTab = null;
  export let onOpenWindow = null;
  export let pinned = false;
  export let onTogglePin = null;
  // Grupos de apps: mover pelo menu, sem entrar em Organizar.
  export let groups = [];
  export let currentGroup = null;
  export let onMoveToGroup = null;
  export let onCreateGroup = null;
  let open = false;
  let copied = false;
  let root;
  $: items = containerMenuItems({ hidden, canToggleHidden: !!onToggleHidden, canOpen: canOpen && !!url, hasAddress: !!url, pinned, canPin: !!onTogglePin });
  async function choose(id) {
    if (id === 'copy-address') {
      copied = await copyText(url);
      // Mantém o menu aberto um instante para mostrar que copiou.
      setTimeout(() => { open = false; copied = false; }, 900);
      return;
    }
    open = false;
    if (id === 'details') onDetails?.();
    if (id === 'toggle-hidden') onToggleHidden?.();
    if (id === 'open-tab') onOpenTab?.();
    if (id === 'open-window') onOpenWindow?.();
    if (id === 'toggle-pin') onTogglePin?.();
  }
  const ICONS = { 'open-tab': ExternalLink, details: SlidersHorizontal, 'open-window': PictureInPicture2 };
</script>

<span class="menu-wrap" bind:this={root}>
  <button type="button" class="more" aria-haspopup="menu" aria-expanded={open}
    aria-label={`${$t('grid.menuOf')} ${name}`} title={$t('grid.menuOf')}
    on:click|stopPropagation={() => (open = !open)}><MoreVertical size={16} /></button>
  {#if open}
    <span class="menu vl-overlay" role="menu" aria-label={`${$t('grid.menuOf')} ${name}`}>
      {#each items as item (item.id)}
        <button type="button" role="menuitem" on:click|stopPropagation={() => choose(item.id)}>
          {#if item.id === 'copy-address'}{#if copied}<Check size={15} />{:else}<Copy size={15} />{/if}
          {:else if item.id === 'toggle-pin'}{#if pinned}<PinOff size={15} />{:else}<Pin size={15} />{/if}
          {:else if item.id === 'toggle-hidden'}{#if hidden}<Eye size={15} />{:else}<EyeOff size={15} />{/if}
          {:else}<svelte:component this={ICONS[item.id]} size={15} />{/if}
          {item.id === 'copy-address' && copied ? $t('grid.copiedAddress') : $t(item.labelKey)}
        </button>
      {/each}
      {#if onMoveToGroup}
        <span class="menu-label"><FolderInput size={14} /> {$t('grid.moveToGroup')}</span>
        <button type="button" role="menuitem" aria-current={currentGroup == null} on:click|stopPropagation={() => { open = false; onMoveToGroup(null); }}>
          {#if currentGroup == null}<Check size={15} />{/if}{$t('grid.noGroup')}
        </button>
        {#each groups as g (g.id)}
          <button type="button" role="menuitem" aria-current={currentGroup === g.id} on:click|stopPropagation={() => { open = false; onMoveToGroup(g.id); }}>
            {#if currentGroup === g.id}<Check size={15} />{/if}{g.name}
          </button>
        {/each}
        {#if onCreateGroup}
          <button type="button" role="menuitem" on:click|stopPropagation={() => { open = false; onCreateGroup(); }}>{$t('grid.createGroup')}…</button>
        {/if}
      {/if}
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
  .menu { position: absolute; top: calc(100% + 4px); right: 0; z-index: 60; display: flex; flex-direction: column; min-width: 230px; padding: 6px; border-radius: 12px; }
  .menu button { display: flex; align-items: center; gap: 9px; min-height: 40px; padding: 9px 10px; border: 0; border-radius: 8px; background: none; color: var(--vl-text); font: inherit; font-size: 13px; text-align: left; white-space: nowrap; cursor: pointer; }
  .menu button:hover, .menu button:focus-visible { background: var(--vl-surface-hover); }
  .menu-label { display: flex; align-items: center; gap: 7px; padding: 10px 10px 4px; font-size: 11px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; color: var(--vl-text-dim); }
  .menu { max-height: min(70vh, 560px); overflow-y: auto; }
  :global(.mobile-shell) .menu button { min-height: 44px; }
</style>
