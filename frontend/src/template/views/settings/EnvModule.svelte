<script>
  import { onMount } from 'svelte';
  import { KeyRound, Save, RotateCw, Undo2, Redo2 } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import Loading from '../../../components/Loading.svelte';

  export let onError = () => {};
  export let onInfo = () => {};

  let items = [];
  let drafts = {};
  let containers = [];
  let target = '';
  let password = '';
  let history = { versions: [], can_back: false, can_forward: false };
  // busy: chave em gravação, ou true nas outras ações.
  let busy = false, loading = true;

  async function load() {
    try {
      const r = await api('/api/env');
      items = r.items || [];
      drafts = Object.fromEntries(items.map((i) => [i.key, i.secret ? '' : i.value]));
      history = await api('/api/env/history');
      const c = await api('/api/containers');
      containers = (Array.isArray(c) ? c : c.containers || []).filter((x) => x.name);
      if (!target && containers.length) target = containers[0].name;
    } catch (e) { onError(e.message); }
    finally { loading = false; }
  }

  async function save(item) {
    busy = item.key;
    try {
      const r = await apiPost(`/api/env/${encodeURIComponent(item.key)}`, { value: drafts[item.key] ?? '' }, 'PUT');
      onInfo(r.message);
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = false; }
  }

  async function move(direction) {
    busy = true;
    try {
      const r = await apiPost(`/api/env/history/${direction}`, {});
      onInfo(r.message);
      await load();
    } catch (e) { onError(e.message); }
    finally { busy = false; }
  }

  async function restart() {
    busy = true;
    try {
      const r = await apiPost(`/api/containers/${encodeURIComponent(target)}/action?action=restart`, {});
      onInfo(r.message);
    } catch (e) { onError(e.message); }
    finally { busy = false; }
  }

  async function cleanup() {
    if (!password) { onError('Digite sua senha para confirmar.'); return; }
    busy = true;
    try {
      const r = await apiPost('/api/env/recreate', { container: target, password });
      password = '';
      onInfo(r.message);
    } catch (e) { onError(e.message); }
    finally { busy = false; }
  }

  onMount(load);
</script>

<div class="panel vl-glass env-panel">
  <div class="panel-head"><h3><KeyRound size={16} /> Variáveis de ambiente</h3></div>
  <p class="muted">Valores do infra/.env. Segredos ficam ocultos: deixe o campo vazio para manter o valor salvo. Depois de salvar, recrie o serviço para ele ler o valor novo.</p>

  {#if loading}<Loading text="Carregando variáveis…" />{/if}
  <div class="env-list">
    {#each items as item (item.key)}
      <div class="env-row">
        <label class="env-name" for={`env-${item.key}`}>{item.key}</label>
        {#if item.secret}
          <input
            id={`env-${item.key}`}
            class="vl-input"
            type="password"
            autocomplete="new-password"
            placeholder={item.has_value ? 'Salvo. Deixe em branco para manter.' : 'Sem valor'}
            bind:value={drafts[item.key]}
          />
        {:else}
          <input id={`env-${item.key}`} class="vl-input" type="text" autocomplete="off" bind:value={drafts[item.key]} />
        {/if}
        <button class="vl-btn vl-btn-sm" disabled={busy} on:click={() => save(item)}>
          {#if busy === item.key}<Loading inline />{:else}<Save size={14} />{/if} Salvar
        </button>
      </div>
    {/each}
  </div>

  <div class="history">
    <h4>Histórico do infra/.env</h4>
    <p class="muted">Cada alteração gera uma versão. Voltar e avançar trocam a versão ativa; a versão ativa só vira o arquivo quando você recria o serviço.</p>
    <div class="apply-row">
      <button class="vl-btn vl-btn-sm" disabled={busy || !history.can_back} on:click={() => move('back')}><Undo2 size={14} /> Voltar</button>
      <button class="vl-btn vl-btn-sm" disabled={busy || !history.can_forward} on:click={() => move('forward')}><Redo2 size={14} /> Avançar</button>
    </div>
    <ul class="versions">
      {#each history.versions as v (v.id)}
        <li class:current={v.current}>
          {v.at.replace('T', ' ').slice(0, 16)} · {v.note} · {v.actor}{v.current ? ' · atual' : ''}
        </li>
      {/each}
    </ul>
  </div>

  <div class="apply">
    <h4><RotateCw size={14} /> Serviço</h4>
    {#if busy === true}<p class="muted"><Loading inline text="Aplicando…" /></p>{/if}
    <div class="apply-row">
      <select class="vl-input" bind:value={target} aria-label="Serviço">
        {#each containers as c}<option value={c.name}>{c.name}</option>{/each}
      </select>
      <button class="vl-btn" disabled={busy || !target} on:click={restart}>Reiniciar container</button>
    </div>
    <p class="muted">Reiniciar mantém a configuração do container. Use a Limpeza para aplicar as variáveis do infra/.env.</p>
    <div class="apply-row">
      <input class="vl-input" type="password" placeholder="Sua senha" autocomplete="current-password" bind:value={password} aria-label="Senha do administrador" />
      <button class="vl-btn vl-btn-primary" disabled={busy || !target} on:click={cleanup}>Voltar aos valores de instalação (Limpeza)</button>
    </div>
  </div>
</div>

<style>
  .panel { padding: 18px; border-radius: var(--vl-radius-lg); display: flex; flex-direction: column; gap: 12px; }
  .panel-head h3 { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; }
  .muted { color: var(--vl-text-muted); font-size: 12.5px; margin: 0; }
  .env-list { display: flex; flex-direction: column; gap: 8px; }
  .env-row { display: grid; grid-template-columns: minmax(160px, 1fr) minmax(0, 2fr) auto; gap: 8px; align-items: center; }
  .env-name { font-family: var(--vl-mono, monospace); font-size: 12.5px; }
  .apply { border-top: 1px solid var(--vl-border); padding-top: 12px; display: flex; flex-direction: column; gap: 8px; }
  .apply h4 { display: flex; align-items: center; gap: 6px; margin: 0; font-size: 13.5px; }
  .history { border-top: 1px solid var(--vl-border); padding-top: 12px; display: flex; flex-direction: column; gap: 8px; }
  .history h4 { margin: 0; font-size: 13.5px; }
  .versions { margin: 0; padding-left: 18px; font-size: 12.5px; color: var(--vl-text-muted); }
  .versions .current { color: var(--vl-text); font-weight: 600; }
  .apply-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  @media (max-width: 640px) {
    .env-row { grid-template-columns: 1fr; }
  }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .env-row { grid-template-columns: minmax(0, 1fr); }
  :global(.mobile-shell) .env-name { overflow-wrap: anywhere; }
</style>
