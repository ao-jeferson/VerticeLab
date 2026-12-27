<script>
  // Endereço do app no domínio, na tela de detalhe. Salvar cria um commit e reinstala o app.
  import { onDestroy, onMount } from 'svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { deployResult, waitDeploy } from '../../lib/deploy.js';
  import { publishTone } from '../../lib/store-install.js';
  import { normalizeSubdomain, subdomainProblem } from '../../lib/app-route.js';
  import { appGitops, apps, routes } from '../../lib/live.js';
  import Loading from '../Loading.svelte';
  export let app;

  const path = `/api/apps/${encodeURIComponent(app.id)}/route`;
  let state = null;
  let subdomain = '';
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
      subdomain = state.subdomain;
    } catch (e) { error = e.status === 404 ? 'Este app não está no repositório Git, então o painel não altera o endereço dele.' : e.message; }
  }
  onMount(load);

  $: problem = subdomainProblem(subdomain);
  $: unchanged = normalizeSubdomain(subdomain) === state?.subdomain;
  $: blocked = busy || !!problem || unchanged || (!!state?.data_risk && !acceptDataLoss);

  async function save() {
    busy = true; msg = '';
    try {
      const r = await apiPost(path, { subdomain, accept_data_loss: acceptDataLoss });
      const deploy = r.update_id ? await waitDeploy(r.update_id, () => alive) : null;
      const done = deploy && deployResult(r, deploy, app.name);
      msg = !deploy ? r.message : deploy.state === 'ok' ? `Endereço alterado para ${normalizeSubdomain(subdomain)}.${state.domain}.` : done.message;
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
    <h3>Endereço no domínio</h3>
    <label class="field">Nome do endereço
      <span class="host">
        <input class="vl-input" bind:value={subdomain} disabled={busy} required autocomplete="off" spellcheck="false" aria-invalid={!!problem} />
        <code>.{state.domain}</code>
      </span>
      {#if problem && subdomain}<small class="bad">{problem}</small>{:else}<small>Hoje: {state.host}. Depois de salvar, o endereço novo precisa chegar a este servidor (DNS ou túnel). A tela de Acesso e o aviso de endereço conferem isso.</small>{/if}
    </label>
    {#if state.data_risk?.lost.length}
      <div class="risk" role="alert">
        <p>Os dados em <code>{state.data_risk.lost.join(', ')}</code> estão só dentro do container e serão apagados. O passo a passo para copiar está em Apps & GitOps.</p>
        <label class="opt"><input type="checkbox" bind:checked={acceptDataLoss} disabled={busy} /> Já copiei os dados, ou não preciso deles</label>
      </div>
    {/if}
    <p class="muted">Salvar cria um commit e reinstala o app, que fica fora do ar por alguns segundos. O endereço antigo deixa de abrir.</p>
    {#if msg}<p class="msg {tone}" role={tone === 'error' ? 'alert' : 'status'}>{msg}</p>{/if}
    <button class="vl-btn vl-btn-primary" disabled={blocked}>{#if busy}<Loading inline text="Aplicando…" />{:else}Salvar endereço{/if}</button>
  </form>
{/if}

<style>
  form { display: flex; flex-direction: column; gap: 14px; margin-top: 22px; }
  h3 { margin: 0; font-size: 14px; }
  form > button { align-self: flex-start; }
  .field { display: flex; flex-direction: column; gap: 4px; font-size: 13px; }
  .host { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .host input { min-width: 0; flex: 1 1 auto; }
  .host code { flex: none; font-size: 12px; overflow-wrap: anywhere; }
  .opt { display: flex; align-items: flex-start; gap: 10px; cursor: pointer; font-size: 14px; }
  .opt input { margin-top: 3px; }
  small, .muted { font-size: 13px; color: var(--vl-text-muted); }
  .bad { color: var(--vl-red); }
  p { margin: 0; }
  .risk { display: flex; flex-direction: column; gap: 8px; padding: 12px; border-radius: 10px; border: 1px solid var(--vl-border-strong); font-size: 13px; overflow-wrap: anywhere; }
  .msg { font-size: 13px; overflow-wrap: anywhere; }
  .msg.ok { color: var(--vl-green); }
  .msg.warn { color: var(--vl-amber); }
  .msg.error { color: var(--vl-red); }
</style>
