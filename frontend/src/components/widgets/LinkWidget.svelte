<script>
  // Um link rápido no Início: abre o endereço salvo em outra aba. Não busca nada no servidor.
  export let widget;
  $: host = (() => { try { return new URL(widget.url).host; } catch { return ''; } })();
</script>

<section class="widget vl-glass">
  <a href={widget.url} target="_blank" rel="noreferrer noopener">
    <strong>{widget.title}</strong>
    <small>{host}</small>
  </a>
</section>

<style>
  .widget { min-width: 0; padding: 16px; border-radius: 10px; }
  a { display: flex; flex-direction: column; gap: 4px; min-width: 0; color: inherit; text-decoration: none; }
  a:hover strong { text-decoration: underline; }
  strong { font-size: 15px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  small { font-size: 12px; color: var(--vl-text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
