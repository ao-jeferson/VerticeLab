<script>
  // Atualizar todos os apps de uma vez: a prévia mostra o que muda e o que está em risco. Nada anda sem revisão e confirmação.
  import { onMount } from 'svelte';
  import { ArrowUpCircle } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { batchBody, batchReview, defaultOn, selectable } from '../../../lib/batch-updates.js';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  let rows = null, failed = false, busy = false, reviewing = false;
  let selected = [], consent = [];

  async function load() {
    failed = false; reviewing = false;
    try {
      rows = (await api('/api/app-updates/batch')).apps;
      selected = rows.filter(defaultOn).map((r) => r.app);
      consent = [];
    } catch { failed = true; }
  }

  const toggle = (list, app) => (list.includes(app) ? list.filter((a) => a !== app) : [...list, app]);
  $: body = rows ? batchBody(rows, selected, consent) : { apps: [], accept_data_loss: [] };

  async function apply() {
    busy = true;
    try {
      const r = await apiPost('/api/app-updates/batch', body);
      onInfo(`${body.apps.length} ${body.apps.length === 1 ? 'app entrou' : 'apps entraram'} na fila. Acompanhe a aba Atualização de cada um.`);
      reviewing = false;
      await load();
      return r;
    } catch (e) {
      onError(e.message);
    } finally { busy = false; }
  }

  onMount(load);
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><ArrowUpCircle size={16} /> Atualizar todos os apps</h3></div>
  {#if failed}
    <p class="muted">Não foi possível ver as versões novas agora.</p>
    <button class="vl-btn vl-btn-sm" type="button" on:click={load}>Tentar de novo</button>
  {:else if !rows}
    <Loading text="Procurando versões novas…" />
  {:else if !rows.length}
    <p class="muted">Nenhum app tem versão nova agora. Versões principais ficam de fora: atualize esses pela aba Atualização de cada app.</p>
    <button class="vl-btn vl-btn-sm" type="button" on:click={load}>Verificar de novo</button>
  {:else if !reviewing}
    <p class="muted">Marque os apps e revise antes de confirmar. Cada um faz backup, troca a versão e volta sozinho se não abrir.</p>
    <ul>
      {#each rows as row (row.app)}
        <li class:risk={row.unsafe.length}>
          <label class="check">
            <input type="checkbox" checked={selected.includes(row.app)} disabled={!selectable(row) || busy}
              on:change={() => (selected = toggle(selected, row.app))} />
            <strong>{row.app}</strong>
          </label>
          <span class="changes">{row.changes.map((c) => `${c.service}: ${c.from} → ${c.to}`).join(' · ')}</span>
          {#if row.error}<span class="warn">Não verificado: {row.error}</span>{/if}
          {#if row.failed_before}<span class="warn">Já falhou nesta versão e voltou à anterior. Fica de fora.</span>{/if}
          {#if row.unsafe.length}
            <span class="warn">Tem dados dentro do container ({row.unsafe.map((u) => u.service).join(', ')}). Atualizar pode apagá-los.</span>
            <label class="check">
              <input type="checkbox" checked={consent.includes(row.app)} disabled={!selected.includes(row.app) || busy}
                on:change={() => (consent = toggle(consent, row.app))} />
              Aceito perder esses dados de {row.app}
            </label>
          {/if}
        </li>
      {/each}
    </ul>
    <div class="row">
      <button class="vl-btn vl-btn-primary" type="button" disabled={!body.apps.length || busy || body.apps.some((a) => rows.find((r) => r.app === a)?.unsafe.length && !consent.includes(a))} on:click={() => (reviewing = true)}>Revisar ({body.apps.length})</button>
    </div>
  {:else}
    <div class="review" role="status">
      <p><strong>{batchReview(body)}</strong></p>
      <ul>{#each body.apps as app (app)}<li><strong>{app}</strong></li>{/each}</ul>
      <div class="row">
        <button class="vl-btn vl-btn-primary" type="button" disabled={busy} on:click={apply}>{busy ? 'Enviando…' : 'Confirmar atualização'}</button>
        <button class="vl-btn" type="button" disabled={busy} on:click={() => (reviewing = false)}>Voltar</button>
      </div>
    </div>
  {/if}
</div>

<style>
  p { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
  .muted { color: var(--vl-text-muted); font-size: 13px; margin-bottom: 10px; }
  .warn { color: var(--vl-amber); font-size: 12px; }
  .changes { color: var(--vl-text-muted); font-size: 12px; }
  ul { list-style: none; margin: 0 0 12px; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  li { display: flex; flex-direction: column; gap: 4px; padding: 10px; border: 1px solid var(--vl-border); border-radius: 10px; font-size: 13px; }
  li.risk { border-color: var(--vl-amber); }
  .row { display: flex; flex-wrap: wrap; gap: 8px; }
  .check { display: flex; align-items: center; gap: 8px; font-size: 13px; }
</style>
