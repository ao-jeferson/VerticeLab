<script>
  // Menu IA próprio (referência 1Panel, VL-120): modelos e gateway num lugar só.
  // Sem a rota no backend, a tela diz isso — nunca fica em branco nem inventa estado.
  import { onMount } from 'svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { t } from '../../../lib/i18n.js';

  let status = null, unavailable = false, testing = false, result = null, error = '', connections = [];

  onMount(async () => {
    try { status = await api('/api/ai/status'); }
    catch { unavailable = true; }
    try { connections = (await api('/api/ai/connections'))?.connections ?? []; }
    catch { connections = []; }
  });

  async function test() {
    testing = true; result = null; error = '';
    try { result = await apiPost('/api/ai/test', {}, 'POST'); }
    catch (e) { error = e.message; }
    testing = false;
  }
</script>

<section class="ai-module vl-glass" aria-label={$t('ai.title')}>
  <h4>{$t('ai.title')}</h4>
  <p class="muted">{$t('ai.subtitle')}</p>
  {#if unavailable}
    <p class="muted" role="status">{$t('ai.unavailable')}</p>
  {:else if status}
    <dl>
      <dt>{$t('ai.status')}</dt><dd>{status.enabled ? $t('ai.on') : $t('ai.off')}</dd>
      <dt>{$t('ai.address')}</dt><dd>{status.base_url || $t('ai.notSet')}</dd>
      <dt>{$t('ai.model')}</dt><dd>{status.model || $t('ai.notSet')}</dd>
      <dt>{$t('ai.key')}</dt><dd>{status.has_key ? $t('ai.keySet') : $t('ai.notSet')}</dd>
    </dl>
    <button class="vl-btn" on:click={test} disabled={testing || !status.enabled}>
      {testing ? $t('ai.testing') : $t('ai.test')}
    </button>
    {#if !status.enabled}<p class="muted">{$t('ai.enableFirst')}</p>{/if}
    {#if result?.ok}<p class="ok" role="status">{$t('cfg.ai.models').replace('{count}', result.modelos)}</p>{/if}
    {#if result && !result.ok}<p class="error" role="alert">{result.motivo}</p>{/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  {/if}
  {#if connections.length}
    <h5>{$t('ai.connections')}</h5>
    <ul class="aliases">
      {#each connections as c}
        <li><strong>{c.name}</strong> · {c.kind} · {c.state}{c.models?.length ? ` · ${$t('cfg.ai.modelsShort').replace('{count}', c.models.length)}` : ''}{c.detail ? ` — ${c.detail}` : ''}</li>
      {/each}
    </ul>
  {/if}
  <h5>{$t('ai.aliases')}</h5>
  <ul class="aliases">
    <li><code>rapido</code> {$t('ai.aliasFast')}</li>
    <li><code>geral</code> {$t('ai.aliasGeneral')}</li>
    <li><code>codigo</code> {$t('ai.aliasCode')}</li>
  </ul>
</section>

<style>
  .ai-module { padding: 16px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 10px; }
  h4, h5 { margin: 0; }
  dl { display: grid; grid-template-columns: auto 1fr; gap: 4px 14px; margin: 0; font-size: 14px; }
  dt { color: var(--vl-text-muted); }
  dd { margin: 0; overflow-wrap: anywhere; }
  .aliases { margin: 0; padding-left: 18px; font-size: 14px; display: grid; gap: 4px; }
  .ok { color: var(--vl-green); margin: 0; }
  .error { color: var(--vl-red); margin: 0; }
</style>
