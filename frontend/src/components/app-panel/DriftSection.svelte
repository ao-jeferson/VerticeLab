<script>
  // Drift: o container não é o que está no Git. Mostra o motivo provável e três caminhos.
  import { apiPost } from '../../lib/api.js';
  import { apps, containers } from '../../lib/live.js';
  import RemoveApp from '../RemoveApp.svelte';
  export let app;
  export let drift;
  export let runtime = null;
  export let warning = null;

  let busy = '';
  let error = '';
  let message = '';

  $: reason = motivo(drift, runtime);

  function motivo(d, r) {
    const items = d?.items ?? [];
    if (r?.status === 'restarting') return 'O container está reiniciando em loop. Costuma ser erro ao subir (variável, porta ou volume) ou healthcheck que nunca passa.';
    if (items.some((i) => i.field === 'estado')) return `O container está ${r?.status ?? 'parado'} e o Git manda rodar. Pode ter caído, sido parado à mão ou falhar no healthcheck.`;
    if (items.some((i) => i.field === 'imagem')) return 'A imagem do container é diferente da que está no Git. Alguém pode ter atualizado à mão, ou o último deploy não terminou.';
    return 'O container e o Git não batem. Confira os detalhes antes de escolher.';
  }

  async function run(key, fn) {
    busy = key; error = ''; message = '';
    try {
      message = await fn();
      apps.refresh();
      containers.refresh();
    } catch (e) {
      error = e.message;
    } finally {
      busy = '';
    }
  }

  const ajustar = () => run('ajustar', async () => (await apiPost(`/api/apps/${encodeURIComponent(app.id)}/redeploy`, { accept_data_loss: false })).message);
  const salvar = () => {
    if (!confirm(`Salvar o estado atual de ${app.id} num branch feature/ com marca de atenção? O branch principal não muda.`)) return;
    return run('salvar', async () => (await apiPost(`/api/apps/${encodeURIComponent(app.id)}/drift/save`, {})).message);
  };
  const rollback = () => {
    if (!confirm(`Voltar ${app.id} para a versão anterior do histórico do Git?`)) return;
    return run('rollback', async () => (await apiPost(`/api/apps/${encodeURIComponent(app.id)}/history/back`, { accept_data_loss: false })).message);
  };
</script>

<section class="drift vl-glass" aria-labelledby="drift-title">
  <h3 id="drift-title">Atenção: drift</h3>
  <p class="reason"><b>Motivo provável:</b> {reason}</p>
  <ul class="details">
    {#each drift.items as it}
      <li>{it.field}: Git <code>{it.git}</code>, container <code>{it.running}</code></li>
    {/each}
  </ul>
  <div class="actions">
    <button class="vl-btn vl-btn-sm" type="button" disabled={!!busy} on:click={ajustar}>{busy === 'ajustar' ? 'Ajustando…' : 'Ajustar à execução'}</button>
    <button class="vl-btn vl-btn-sm" type="button" disabled={!!busy} on:click={salvar}>{busy === 'salvar' ? 'Salvando…' : 'Salvar no repositório com atenção'}</button>
    <button class="vl-btn vl-btn-sm" type="button" disabled={!!busy} on:click={rollback}>{busy === 'rollback' ? 'Voltando…' : 'Rollback (versão anterior)'}</button>
    <RemoveApp name={app.id} unsaved={warning?.folders} onRemoved={(r) => { message = r.message; apps.refresh(); containers.refresh(); }} verb="Excluir" />
  </div>
  <p class="hint">Ajustar: reaplica o Git sem commit. Salvar: grava o estado num branch feature/ para revisão. Excluir: remove o app; os dados seguem a confirmação de sempre.</p>
  {#if error}<p class="err" role="alert">{error}</p>{/if}
  {#if message}<p class="ok" role="status">{message}</p>{/if}
</section>

<style>
  .drift { padding: 16px; margin: 16px 0; border-left: 4px solid var(--vl-amber); }
  h3 { margin: 0 0 8px; font-size: 16px; }
  .reason, .hint { font-size: 13px; color: var(--vl-text-muted); margin: 6px 0; }
  .details { font-size: 13px; margin: 6px 0 10px; padding-left: 18px; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .err { color: var(--vl-danger, #c0392b); font-size: 13px; }
  .ok { font-size: 13px; }
</style>
