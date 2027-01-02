<script>
  // Endereços do app no domínio [C19]: várias rotas, uma principal, porta e HTTPS por rota.
  // Salvar cria um commit e reinstala o app.
  import { onDestroy, onMount } from 'svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { deployResult, waitDeploy } from '../../lib/deploy.js';
  import { publishTone } from '../../lib/store-install.js';
  import { normalizeSubdomain, subdomainProblem } from '../../lib/app-route.js';
  import { t } from '../../lib/i18n.js';
  import { appGitops, apps, routes } from '../../lib/live.js';
  import Loading from '../Loading.svelte';
  export let app;

  const path = `/api/apps/${encodeURIComponent(app.id)}/route`;
  let state = null;
  let items = [];
  let acceptDataLoss = false;
  let error = '';
  let msg = '';
  let tone = 'ok';
  let busy = false;
  let alive = true;
  onDestroy(() => (alive = false));

  async function load() {
    try {
      state = await api(path);
      items = (state.routes?.length ? state.routes : [{ subdomain: state.subdomain, primary: true }])
        .map((r) => ({ subdomain: r.subdomain, primary: !!r.primary, port: r.port ?? '', https: !!r.https }));
    } catch (e) { error = e.status === 404 ? 'Este app não está no repositório Git, então o painel não altera o endereço dele.' : e.message; }
  }
  onMount(load);

  $: problems = items.map((r) => subdomainProblem(r.subdomain));
  $: duplicated = new Set(items.map((r) => normalizeSubdomain(r.subdomain))).size !== items.length;
  $: unchanged = JSON.stringify(items.map((r) => [normalizeSubdomain(r.subdomain), r.primary, r.port || null, r.https]))
    === JSON.stringify((state?.routes || []).map((r) => [r.subdomain, !!r.primary, r.port ?? null, !!r.https]));
  $: blocked = busy || !items.length || duplicated || problems.some(Boolean) || unchanged || (!!state?.data_risk && !acceptDataLoss);

  function add() { items = [...items, { subdomain: '', primary: false, port: items[0]?.port ?? '', https: false }]; }
  function remove(i) {
    items = items.filter((_, j) => j !== i);
    if (items.length && !items.some((r) => r.primary)) items[0].primary = true;
    items = items;
  }
  function makePrimary(i) { items = items.map((r, j) => ({ ...r, primary: j === i })); }

  async function save() {
    busy = true; msg = '';
    try {
      const payload = items.map((r) => ({ subdomain: normalizeSubdomain(r.subdomain), primary: r.primary,
        port: r.port === '' ? null : Number(r.port), https: r.https }));
      const r = await apiPost(path, { routes: payload, accept_data_loss: acceptDataLoss });
      const deploy = r.update_id ? await waitDeploy(r.update_id, () => alive) : null;
      const done = deploy && deployResult(r, deploy, app.name, $t);
      msg = !deploy ? r.message : deploy.state === 'ok' ? 'Endereços atualizados.' : done.message;
      tone = deploy ? publishTone(done) : r.status === 'committed' ? 'warn' : 'ok';
      await Promise.all([load(), routes.refresh(), apps.refresh(), appGitops(app.id).refresh()]);
    } catch (e) { msg = e.message; tone = 'error'; }
    busy = false;
  }
</script>

{#if error}
  <p class="muted">{error}</p>
{:else if !state}
  <Loading text="Lendo o endereço do app…" />
{:else if state.available}
  <form on:submit|preventDefault={save}>
    <h3>{$t('routes.title')}</h3>
    {#each items as item, i}
      <div class="route">
        <label class="field grow">
          <span class="host">
            <input class="vl-input" bind:value={item.subdomain} disabled={busy} required autocomplete="off" spellcheck="false" aria-invalid={!!problems[i]} />
            <code>.{state.domain}</code>
          </span>
          {#if problems[i] && item.subdomain}<small class="bad">{problems[i]}</small>{/if}
        </label>
        <label class="field port">{$t('routes.port')}
          <input class="vl-input" type="number" min="1" max="65535" bind:value={item.port} disabled={busy} />
        </label>
        <label class="opt"><input type="checkbox" bind:checked={item.https} disabled={busy} /> {$t('routes.https')}</label>
        <label class="opt"><input type="radio" name="primary-route" checked={item.primary} disabled={busy} on:change={() => makePrimary(i)} /> {$t('routes.primary')}</label>
        {#if items.length > 1}<button type="button" class="vl-btn vl-btn-sm" disabled={busy} on:click={() => remove(i)}>{$t('routes.remove')}</button>{/if}
      </div>
    {/each}
    {#if duplicated}<small class="bad">O mesmo endereço aparece duas vezes.</small>{/if}
    <button type="button" class="vl-btn vl-btn-sm add" disabled={busy} on:click={add}>{$t('routes.add')}</button>
    <small>Depois de salvar, cada endereço novo precisa chegar a este servidor (DNS ou túnel).</small>
    {#if state.data_risk?.lost.length}
      <div class="risk" role="alert">
        <p>Os dados em <code>{state.data_risk.lost.join(', ')}</code> estão só dentro do container e serão apagados.</p>
        <label class="opt"><input type="checkbox" bind:checked={acceptDataLoss} disabled={busy} /> Já copiei os dados, ou não preciso deles</label>
      </div>
    {/if}
    <p class="muted">Salvar cria um commit e reinstala o app, que fica fora do ar por alguns segundos.</p>
    {#if msg}<p class="msg {tone}" role={tone === 'error' ? 'alert' : 'status'}>{msg}</p>{/if}
    <button class="vl-btn vl-btn-primary" disabled={blocked}>{#if busy}<Loading inline text="Aplicando…" />{:else}{$t('routes.save')}{/if}</button>
  </form>
{/if}

<style>
  form { display: flex; flex-direction: column; gap: 14px; margin-top: 22px; }
  h3 { margin: 0; font-size: 14px; }
  form > button { align-self: flex-start; }
  .route { display: flex; flex-wrap: wrap; align-items: end; gap: 10px; }
  .field { display: flex; flex-direction: column; gap: 4px; font-size: 13px; }
  .grow { flex: 1 1 200px; }
  .port { width: 110px; }
  .host { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .host input { min-width: 0; flex: 1 1 auto; }
  .host code { flex: none; font-size: 12px; overflow-wrap: anywhere; }
  .opt { display: flex; align-items: center; gap: 6px; cursor: pointer; font-size: 13px; min-height: 44px; }
  small, .muted { font-size: 13px; color: var(--vl-text-muted); }
  .bad { color: var(--vl-red); }
  p { margin: 0; }
  .risk { display: flex; flex-direction: column; gap: 8px; padding: 12px; border-radius: 10px; border: 1px solid var(--vl-border-strong); font-size: 13px; }
  .msg { font-size: 13px; }
  .msg.ok { color: var(--vl-green); }
  .msg.warn { color: var(--vl-amber); }
  .msg.error { color: var(--vl-red); }
</style>
