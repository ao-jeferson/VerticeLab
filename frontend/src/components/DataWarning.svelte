<script>
  // App em uso com dados só dentro do container. O painel avisa e mostra os passos; não move nem apaga nada.
  export let name;
  export let warning; // { folders, commands }
</script>

<div class="data-warning" role="alert">
  <strong>Os dados de {name} podem ser perdidos</strong>
  <p>
    {warning.folders.length > 1 ? 'As pastas' : 'A pasta'} <code>{warning.folders.join(', ')}</code>
    {warning.folders.length > 1 ? 'ficam' : 'fica'} só dentro do container. Trocar a versão, publicar de novo, remover o app ou recriar o container apaga o que está ali.
  </p>
  <p>Para guardar os dados, rode no servidor e depois publique o app de novo pela Loja:</p>
  <pre>{warning.commands.join('\n')}</pre>
  <p>O app fica parado entre a cópia e a publicação. Se um comando falhar, não publique: <code>sudo docker start {name}</code> volta ao estado anterior.</p>
</div>

<style>
  .data-warning {
    display: flex; flex-direction: column; gap: 8px; padding: 12px 14px; border-radius: 12px; min-width: 0;
    font-size: 13px; background: var(--vl-amber-soft); border: 1px solid var(--vl-amber); overflow-wrap: anywhere;
  }
  p { margin: 0; }
  pre { margin: 0; padding: 10px; border-radius: 8px; overflow-x: auto; font-size: 12px; background: rgba(0, 0, 0, 0.16); border: 1px solid var(--vl-border); }
</style>
