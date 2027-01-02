<script>
  // Limite de pedidos e bloqueio por país da rota do app. Salvar cria um commit e pede o deploy.
  import { onDestroy, onMount } from 'svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { deployResult, waitDeploy } from '../../lib/deploy.js';
  import { t } from '../../lib/i18n.js';
  import { publishTone } from '../../lib/store-install.js';
  import { appGitops, routes } from '../../lib/live.js';
  import Loading from '../Loading.svelte';
    export let app;

  const path = `/api/apps/${encodeURIComponent(app.id)}/protection`;
  let saved = null;
  let form = null;
  let error = '';
  let msg = '';
  let tone = 'ok';
  let busy = false;
  let alive = true;
  onDestroy(() => (alive = false));

  async function load() {
    try {
      saved = await api(path);
      form = { ratelimit: saved.ratelimit, geoblock: saved.geoblock, countries: saved.countries || 'BR', accept_data_loss: false };
    } catch (e) { error = e.status === 404 ? $t('ap.access.notInGit') : e.message; }
  }
  onMount(load);

  async function save() {
    busy = true; msg = '';
    try {
      const r = await apiPost(path, form);
      const deploy = r.update_id ? await waitDeploy(r.update_id, () => alive) : null;
      const done = deploy && deployResult(r, deploy, app.name, $t);
      msg = !deploy ? r.message : deploy.state === 'ok' ? $t('ap.access.applied') : done.message;
      tone = deploy ? publishTone(done) : r.status === 'committed' ? 'warn' : 'ok';
      await Promise.all([load(), routes.refresh(), appGitops(app.id).refresh()]);
    } catch (e) { msg = e.message; tone = 'error'; }
    busy = false;
  }
</script>

{#if error}
  <p class="muted">{error}</p>
{:else if !form}
  <Loading text={$t('ap.access.loading')} />
{:else if !saved.available}
  <p class="muted">{$t('ap.access.unavailable')}</p>
{:else}
  <form on:submit|preventDefault={save}>
    <label class="opt">
      <input type="checkbox" bind:checked={form.ratelimit} disabled={busy} />
      <span><strong>{$t('ap.access.rateTitle')}</strong><small>{$t('ap.access.rateHint')}</small></span>
    </label>
    <label class="opt">
      <input type="checkbox" bind:checked={form.geoblock} disabled={busy} />
      <span><strong>{$t('ap.access.geoTitle')}</strong><small>{$t('ap.access.geoHint')}</small></span>
    </label>
    {#if form.geoblock}
      <label class="field">{$t('ap.access.countries')}
        <input class="vl-input" bind:value={form.countries} disabled={busy} required placeholder="BR, PT" autocapitalize="characters" autocomplete="off" spellcheck="false" />
        <small>{$t(saved.direct ? 'ap.access.countriesDirect' : 'ap.access.countriesCloudflare')}</small>
      </label>
    {/if}
    <p class="muted">{$t('ap.common.saveReinstallNote')}</p>
    {#if saved.data_risk?.lost.length}
      <div class="risk" role="alert">
        <p>{$t('ap.common.dataRiskBefore')} <code>{saved.data_risk.lost.join(', ')}</code> {$t('ap.access.dataRiskAfter')}</p>
        <label class="opt"><input type="checkbox" bind:checked={form.accept_data_loss} disabled={busy} /> {$t('ap.common.acceptDataLoss')}</label>
      </div>
    {/if}
    {#if msg}<p class="msg {tone}" role={tone === 'error' ? 'alert' : 'status'}>{msg}</p>{/if}
    <button class="vl-btn vl-btn-primary" disabled={busy || (!!saved.data_risk && !form.accept_data_loss)}>{#if busy}<Loading inline text={$t('ap.common.applying')} />{:else}{$t('ap.common.save')}{/if}</button>
  </form>
{/if}

<style>
  form { display: flex; flex-direction: column; gap: 14px; }
  form > button { align-self: flex-start; }
  .opt { display: flex; align-items: flex-start; gap: 10px; cursor: pointer; font-size: 14px; }
  .opt input { margin-top: 3px; }
  .opt span, .field { display: flex; flex-direction: column; gap: 4px; }
  .field { font-size: 13px; }
  small, .muted { font-size: 13px; color: var(--vl-text-muted); }
  p { margin: 0; }
  .risk { display: flex; flex-direction: column; gap: 8px; padding: 12px; border-radius: 10px; border: 1px solid var(--vl-border-strong); font-size: 13px; overflow-wrap: anywhere; }
  .msg { font-size: 13px; overflow-wrap: anywhere; }
  .msg.ok { color: var(--vl-green); }
  .msg.warn { color: var(--vl-amber); }
  .msg.error { color: var(--vl-red); }
</style>
