<script>
  // QR code do texto salvo, gerado no próprio navegador. Nada sai do aparelho.
  import QRCode from 'qrcode';
  export let widget;

  let svg = '';
  let error = '';
  $: render(widget.text);

  async function render(text) {
    try {
      svg = await QRCode.toString(text, { type: 'svg', margin: 1, width: 200, errorCorrectionLevel: 'M' });
      error = '';
    } catch (e) {
      svg = '';
      error = 'Não foi possível gerar este QR code.';
    }
  }
</script>

<section class="widget vl-glass" aria-label={`QR code ${widget.title}`}>
  <header><strong>{widget.title}</strong></header>
  {#if svg}
    <div class="qr" role="img" aria-label={`QR code de ${widget.text.slice(0, 60)}`}>{@html svg}</div>
  {:else if error}
    <p role="alert">{error}</p>
  {/if}
  <small title={widget.text}>{widget.text}</small>
</section>

<style>
  .widget { display: flex; flex-direction: column; align-items: center; gap: 10px; min-width: 0; padding: 16px; border-radius: 14px; }
  header { align-self: stretch; font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .qr { width: min(200px, 100%); background: #fff; padding: 6px; border-radius: 10px; }
  .qr :global(svg) { display: block; width: 100%; height: auto; }
  small { max-width: 100%; font-size: 12px; color: var(--vl-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  p { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
</style>
