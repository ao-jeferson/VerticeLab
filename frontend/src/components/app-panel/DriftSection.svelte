<script>
  // Drift: o container não é o que está no Git. Mostra o motivo provável e três caminhos.
  import { apiPost } from '../../lib/api.js';
  import { apps, containers } from '../../lib/live.js';
  import RemoveApp from '../RemoveApp.svelte';
  import { statusLabel } from '../../lib/apps.js';
  import { t } from '../../lib/i18n.js';
  export let app;
  export let drift;
  export let runtime = null;
  export let warning = null;

  let busy = '';
  let error = '';
  let message = '';

  $: reason = motivo(drift, runtime, $t);
  const FIELD_KEYS = { estado: 'ap.drift.fieldState', imagem: 'ap.overview.image' };

  function motivo(d, r, tr) {
    const items = d?.items ?? [];
    if (r?.status === 'restarting') return tr('ap.drift.reasonRestarting');
    if (items.some((i) => i.field === 'estado')) return tr('ap.drift.reasonState').replace('{status}', statusLabel(r?.status ?? 'exited', tr).toLowerCase());
    if (items.some((i) => i.field === 'imagem')) return tr('ap.drift.reasonImage');
    return tr('ap.drift.reasonGeneric');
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
    if (!confirm($t('ap.drift.saveConfirm').replace('{name}', app.id))) return;
    return run('salvar', async () => (await apiPost(`/api/apps/${encodeURIComponent(app.id)}/drift/save`, {})).message);
  };
  const rollback = () => {
    if (!confirm($t('ap.drift.rollbackConfirm').replace('{name}', app.id))) return;
    return run('rollback', async () => (await apiPost(`/api/apps/${encodeURIComponent(app.id)}/history/back`, { accept_data_loss: false })).message);
  };
</script>

<section class="drift vl-glass" aria-labelledby="drift-title">
  <h3 id="drift-title">{$t('ap.drift.title')}</h3>
  <p class="reason"><b>{$t('ap.drift.likelyReason')}</b> {reason}</p>
  <ul class="details">
    {#each drift.items as it}
      <li>{FIELD_KEYS[it.field] ? $t(FIELD_KEYS[it.field]) : it.field}: Git <code>{it.git}</code>, container <code>{it.running}</code></li>
    {/each}
  </ul>
  <div class="actions">
    <button class="vl-btn vl-btn-sm" type="button" disabled={!!busy} on:click={ajustar}>{busy === 'ajustar' ? $t('ap.drift.adjusting') : $t('ap.drift.adjust')}</button>
    <button class="vl-btn vl-btn-sm" type="button" disabled={!!busy} on:click={salvar}>{busy === 'salvar' ? $t('ap.drift.saving') : $t('ap.drift.saveAttention')}</button>
    <button class="vl-btn vl-btn-sm" type="button" disabled={!!busy} on:click={rollback}>{busy === 'rollback' ? $t('ap.drift.rollingBack') : $t('ap.drift.rollback')}</button>
    <RemoveApp name={app.id} unsaved={warning?.folders} onRemoved={(r) => { message = r.message; apps.refresh(); containers.refresh(); }} verb={$t('ap.drift.deleteVerb')} />
  </div>
  <p class="hint">{$t('ap.drift.hint')}</p>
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
