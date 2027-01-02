<script>
  // Menu de contexto próprio do painel: intercepta o botão direito em todo o
  // VerticeLab e oferece opções coerentes com onde o clique caiu (campo,
  // link, imagem, seleção, terminal ou página). Nunca o menu do sistema.
  // Menus específicos existentes (app no Início, widget) chamam
  // preventDefault antes e vencem: aqui só abrimos se ninguém tratou.
  import { tick } from 'svelte';
  import {
    ArrowLeft, ArrowRight, ClipboardPaste, Copy, Download, ExternalLink, Image,
    Link2, Palette, RotateCw, Scissors, Search, SquareCheckBig,
  } from 'lucide-svelte';
  import { contextMenuItems } from '../lib/context-menu.js';
  import { copyText } from '../lib/clipboard.js';
  import { showToast } from '../lib/toast.js';
  import { t } from '../lib/i18n.js';
  import { activeRoute, searchOpen, settingsSection } from '../template/store.js';

  export let canSearch = false;
  export let canSettings = false;

  const ICONS = {
    cut: Scissors, copy: Copy, paste: ClipboardPaste, selectAll: SquareCheckBig,
    openLink: Link2, openLinkTab: ExternalLink, copyLink: Copy,
    openImage: Image, copyImageAddress: Copy, saveImage: Download,
    back: ArrowLeft, forward: ArrowRight, reload: RotateCw,
    copyPageAddress: Link2, search: Search, appearance: Palette,
  };
  const EDITABLE = 'textarea, input:not([type]), input[type="text"], input[type="search"], input[type="password"], input[type="email"], input[type="url"], input[type="tel"], input[type="number"], [contenteditable]:not([contenteditable="false"])';

  let menu = null; // { items, x, y, target, href, src, selectionText, kind }
  let menuEl;
  let pos = { left: 0, top: 0 };

  function selectionOf(target) {
    if (target && 'selectionStart' in target && target.selectionStart != null) {
      return target.value.slice(target.selectionStart, target.selectionEnd);
    }
    return window.getSelection()?.toString() ?? '';
  }

  async function onContextMenu(event) {
    if (event.defaultPrevented) return; // menu específico já tratou
    event.preventDefault();
    const el = event.target instanceof Element ? event.target : null;
    const editable = el?.closest(EDITABLE);
    const terminal = el?.closest('.xterm');
    const link = el?.closest('a[href]');
    const image = el?.closest('img[src]');
    const selectionText = selectionOf(editable);
    let kind = 'page';
    if (editable) kind = 'editable';
    else if (terminal) kind = 'terminal';
    else if (link) kind = 'link';
    else if (image) kind = 'image';
    else if (selectionText) kind = 'selection';
    menu = {
      kind,
      x: event.clientX,
      y: event.clientY,
      target: editable ?? terminal ?? el,
      href: link?.href ?? '',
      src: image?.currentSrc || image?.src || '',
      selectionText,
      items: contextMenuItems({
        kind,
        hasSelection: !!selectionText,
        readOnly: !!(editable && (editable.readOnly || editable.disabled)),
        canSearch,
        canSettings,
      }),
    };
    pos = { left: menu.x, top: menu.y };
    await tick();
    if (!menuEl) return;
    const rect = menuEl.getBoundingClientRect();
    pos = {
      left: Math.max(8, Math.min(menu.x, window.innerWidth - rect.width - 8)),
      top: Math.max(8, Math.min(menu.y, window.innerHeight - rect.height - 8)),
    };
    menuEl.querySelector('button:not(:disabled)')?.focus();
  }

  function close() { menu = null; }

  async function pasteInto(target, kind) {
    let text = '';
    try { text = await navigator.clipboard.readText(); } catch { return; }
    if (!text || !target) return;
    if (kind === 'terminal') {
      const area = target.querySelector('textarea');
      area?.focus();
      const data = new DataTransfer();
      data.setData('text/plain', text);
      area?.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));
      return;
    }
    target.focus();
    if ('setRangeText' in target) {
      target.setRangeText(text, target.selectionStart ?? target.value.length, target.selectionEnd ?? target.value.length, 'end');
      target.dispatchEvent(new Event('input', { bubbles: true }));
    } else {
      document.execCommand('insertText', false, text);
    }
  }

  async function copyWithToast(text, link = false) {
    const ok = await copyText(text);
    showToast($t(ok ? (link ? 'toast.linkCopied' : 'toast.copied') : 'toast.copyFailed'), ok ? 'ok' : 'error');
    return ok;
  }

  async function choose(id) {
    const m = menu;
    close();
    if (!m) return;
    const target = m.target;
    if (id === 'copy') await copyWithToast(m.selectionText);
    else if (id === 'cut') {
      await copyWithToast(m.selectionText);
      target?.focus();
      if (target && 'setRangeText' in target) {
        target.setRangeText('', target.selectionStart, target.selectionEnd, 'end');
        target.dispatchEvent(new Event('input', { bubbles: true }));
      } else document.execCommand('delete');
    } else if (id === 'paste') await pasteInto(target, m.kind);
    else if (id === 'selectAll') {
      target?.focus();
      if (target && 'select' in target) target.select();
      else if (target) window.getSelection()?.selectAllChildren(target);
    } else if (id === 'openLink') window.location.assign(m.href);
    else if (id === 'openLinkTab' || id === 'openImage') window.open(id === 'openImage' ? m.src : m.href, '_blank', 'noopener');
    else if (id === 'copyLink') await copyWithToast(m.href, true);
    else if (id === 'copyImageAddress') await copyWithToast(m.src, true);
    else if (id === 'saveImage') {
      const a = document.createElement('a');
      a.href = m.src;
      a.download = '';
      a.rel = 'noopener';
      a.click();
    } else if (id === 'back') window.history.back();
    else if (id === 'forward') window.history.forward();
    else if (id === 'reload') window.location.reload();
    else if (id === 'copyPageAddress') await copyWithToast(window.location.href, true);
    else if (id === 'search') searchOpen.set(true);
    else if (id === 'appearance') { settingsSection.set('aparencia'); activeRoute.set('configuracoes'); }
  }

  function onKeydown(event) {
    if (!menu) return;
    if (event.key === 'Escape') { close(); return; }
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const buttons = [...menuEl.querySelectorAll('button:not(:disabled)')];
    if (!buttons.length) return;
    const i = buttons.indexOf(document.activeElement);
    const next = event.key === 'Home' ? 0
      : event.key === 'End' ? buttons.length - 1
      : event.key === 'ArrowDown' ? (i + 1) % buttons.length
      : (i - 1 + buttons.length) % buttons.length;
    buttons[next].focus();
  }
</script>

<svelte:window
  on:contextmenu={onContextMenu}
  on:keydown={onKeydown}
  on:click={(e) => { if (menu && menuEl && !menuEl.contains(e.target)) close(); }}
  on:scroll|capture={() => menu && close()}
  on:resize={() => menu && close()} />

{#if menu}
  <div class="ctx-menu vl-overlay" role="menu" aria-label={$t('context.menu')} bind:this={menuEl}
    style="left: {pos.left}px; top: {pos.top}px">
    {#each menu.items as item (item.id)}
      {#if item.separatorBefore}<div class="sep" role="separator"></div>{/if}
      <button type="button" role="menuitem" disabled={item.disabled} aria-disabled={item.disabled}
        on:click={() => choose(item.id)}>
        <svelte:component this={ICONS[item.id]} size={15} />
        {$t(item.labelKey)}
      </button>
    {/each}
  </div>
{/if}

<style>
  .ctx-menu {
    position: fixed;
    z-index: 200;
    display: flex;
    flex-direction: column;
    min-width: 230px;
    padding: 6px;
    border-radius: 10px;
    animation: ctx-in 120ms ease-out;
    transform-origin: top left;
  }
  .ctx-menu button {
    display: flex;
    align-items: center;
    gap: 9px;
    min-height: 40px;
    padding: 9px 10px;
    border: 0;
    border-radius: 8px;
    background: none;
    color: var(--vl-text);
    font: inherit;
    font-size: 13px;
    text-align: left;
    white-space: nowrap;
    cursor: pointer;
  }
  .ctx-menu button:hover:not(:disabled),
  .ctx-menu button:focus-visible { background: var(--vl-surface-hover); outline: none; }
  .ctx-menu button:disabled { color: var(--vl-text-dim); cursor: default; }
  .sep { height: 1px; margin: 5px 8px; background: var(--vl-border); }
  @keyframes ctx-in {
    from { opacity: 0; transform: scale(0.97) translateY(-2px); }
    to { opacity: 1; transform: none; }
  }
  @media (prefers-reduced-motion: reduce) {
    .ctx-menu { animation: none; }
  }
  :global(.mobile-shell) .ctx-menu button { min-height: 44px; }
</style>
