<script>
  // Janela de detalhe. <dialog> nativo: Esc fecha, e o foco fica preso e volta para quem abriu.
  import { onMount } from 'svelte';
  import { X } from 'lucide-svelte';
  import { closeOnBack } from '../lib/layers.js';
  export let title = '';
  export let onClose = () => {};
  export let wide = false;
  // Devolva false para manter a janela aberta, por exemplo com alterações não salvas.
  export let canClose = () => true;
  let el;
  let layer;
  onMount(() => {
    el.showModal();
    layer = closeOnBack(back);
    return () => layer.release();
  });
  export const close = () => canClose() && el.close();

  // Voltar já saiu da entrada desta janela no histórico: se ela fica aberta, precisa de outra.
  function back() {
    if (canClose()) return el.close();
    layer.release();
    layer = closeOnBack(back);
  }

  // O navegador pode fechar à força, por exemplo no segundo Esc seguido: sem permissão, reabre.
  function closed() {
    if (canClose()) onClose();
    else el.showModal();
  }
</script>

<!-- svelte-ignore a11y-click-events-have-key-events a11y-no-noninteractive-element-interactions -->
<dialog bind:this={el} class:wide aria-label={title} on:close={closed} on:cancel={(e) => { if (e.target === el && !canClose()) e.preventDefault(); }} on:click={(e) => e.target === el && close()}>
  <div class="box">
    <header>
      <h2>{title}</h2>
      <button type="button" aria-label="Fechar" on:click={close}><X size={16} /></button>
    </header>
    <div class="body"><slot /></div>
  </div>
</dialog>

<style>
  dialog { width: min(680px, calc(100vw - 24px)); max-height: min(80vh, 760px); padding: 0; border: 1px solid var(--vl-border-strong); border-radius: 16px; background: var(--vl-surface-solid); color: var(--vl-text); box-shadow: var(--vl-shadow); }
  dialog.wide { width: min(1000px, calc(100vw - 24px)); max-height: calc(100vh - 24px); max-height: calc(100dvh - 24px); }
  dialog::backdrop { background: rgba(0, 0, 0, 0.55); }
  header { position: sticky; top: 0; z-index: 1; display: flex; align-items: center; justify-content: space-between; padding: 14px 18px; background: var(--vl-surface-solid); border-bottom: 1px solid var(--vl-border); }
  h2 { margin: 0; font-size: 16px; font-weight: 600; }
  header button { display: grid; place-items: center; width: 32px; height: 32px; border-radius: 8px; border: 1px solid var(--vl-border); background: none; color: var(--vl-text); cursor: pointer; }
  header button:hover { background: var(--vl-surface-hover); }
  .body { padding: 16px 18px 20px; }
</style>
