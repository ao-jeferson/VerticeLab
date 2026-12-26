<script>
  // Versões do docker-compose.yml de um app. Aplicar uma versão cria um commit novo e pede o deploy ao Komodo,
  // por isso toda troca passa por uma confirmação que mostra a versão de destino.
  // Monte dentro de {#key name}: o estado pertence a um único app.
  import { onDestroy, onMount } from 'svelte';
  import { ArrowLeft, ArrowRight, History } from 'lucide-svelte';
  import { api, apiPost } from '../lib/api.js';
  import { me, appGitops } from '../lib/live.js';
  import { neighbors, resultTone, historyError, formatWhen } from '../lib/versions.js';
  import { deployResult, waitDeploy } from '../lib/deploy.js';
  import { publishTone } from '../lib/store-install.js';
  import Loading from './Loading.svelte';

  export let name;

  let history = null;
  let error = '';
  let pending = null;
  let accepted = false; // confirmação de perda de dados, pedida quando a versão traz data_risk
  let busy = false;
  let msg = '';
  let tone = 'ok';
  let alive = true;
  onDestroy(() => (alive = false));

  const base = `/api/apps/${encodeURIComponent(name)}/versions`;

  $: isAdmin = $me.data?.role === 'admin';
  $: targets = history ? neighbors(history) : { back: null, forward: null };
  $: locked = busy || !isAdmin;

  async function load() {
    error = '';
    try { history = await api(base); }
    catch (e) { history = null; error = historyError(e); }
  }

  function ask(version) {
    pending = version;
    accepted = false;
    msg = '';
  }

  // Aplica pelo SHA também em Voltar/Avançar: garante que vai ao ar a versão confirmada,
  // mesmo que outra publicação tenha entrado no Git depois que a lista foi lida.
  async function apply() {
    busy = true; msg = '';
    try {
      const r = await apiPost(`${base}/${pending.sha}/apply`, { accept_data_loss: accepted });
      const deploy = r.update_id ? await waitDeploy(r.update_id, () => alive) : null;
      if (deploy) {
        const done = deployResult(r, deploy, name);
        msg = deploy.state === 'ok' ? r.message.replace(', enviada ao Komodo.', ', já instalada.') : done.message;
        tone = publishTone(done);
      } else { msg = r.message; tone = resultTone(r); }
    } catch (e) { msg = e.message; tone = 'error'; }
    pending = null;
    await Promise.all([load(), appGitops(name).refresh()]);
    busy = false;
  }

  onMount(load);
</script>

<section class="versions vl-glass" aria-labelledby="versions-title">
  <div class="head">
    <h3 id="versions-title"><History size={16} /> Versões</h3>
    {#if history}
      <div class="nav">
        <button class="vl-btn vl-btn-sm" disabled={locked || !targets.back} on:click={() => ask(targets.back)}><ArrowLeft size={13} /> Voltar</button>
        <button class="vl-btn vl-btn-sm" disabled={locked || !targets.forward} on:click={() => ask(targets.forward)}><ArrowRight size={13} /> Avançar</button>
      </div>
    {/if}
  </div>

  {#if msg}<p class="msg {tone}" role={tone === 'error' ? 'alert' : 'status'}>{msg}</p>{/if}

  {#if pending}
    <div class="confirm" role="group" aria-label="Confirmar troca de versão">
      <p>Aplicar a versão <code>{pending.sha.slice(0, 7)}</code> de {formatWhen(pending.at)} em <strong>{name}</strong>? Isso cria um commit novo no Git e pede o deploy ao Komodo.</p>
      {#if pending.data_risk}
        <div class="risk" role="alert">
          {#if pending.data_risk.lost.length}
            <p>Os dados em <code>{pending.data_risk.lost.join(', ')}</code> estão só dentro do container e serão apagados. Para guardar, siga antes os passos do aviso acima.</p>
          {/if}
          {#if pending.data_risk.hidden.length}
            <p>Essa versão não usa a pasta do servidor para <code>{pending.data_risk.hidden.join(', ')}</code>. O app vai abrir sem os dados atuais, que continuam em <code>/srv/stacks/{name}</code>.</p>
          {/if}
          <label><input type="checkbox" bind:checked={accepted} disabled={busy} /> {pending.data_risk.lost.length ? 'Já copiei os dados, ou não preciso deles' : 'Entendi, trocar mesmo assim'}</label>
        </div>
      {/if}
      <div class="nav">
        <button class="vl-btn vl-btn-sm vl-btn-primary" disabled={busy || (!!pending.data_risk && !accepted)} on:click={apply}>{#if busy}<Loading inline text="Aplicando…" />{:else}Confirmar{/if}</button>
        <button class="vl-btn vl-btn-sm" disabled={busy} on:click={() => (pending = null)}>Cancelar</button>
      </div>
    </div>
  {/if}

  {#if error}
    <p class="muted">{error}</p>
  {:else if !history}
    <Loading text="Carregando versões…" />
  {:else}
    {#if $me.data && !isAdmin}<p class="muted">Só administradores trocam a versão de um app.</p>{/if}
    <ul class="list">
      {#each history.versions as v (v.sha)}
        <li class="row" class:current={v.current} aria-current={v.current ? 'true' : undefined}>
          <div class="info">
            <div class="subject">{v.subject}</div>
            <div class="meta"><code>{v.sha.slice(0, 7)}</code> · {formatWhen(v.at)}</div>
          </div>
          {#if v.current}
            <span class="vl-badge vl-badge-green">atual</span>
          {:else}
            <button class="vl-btn vl-btn-sm" disabled={locked} aria-label={`Aplicar a versão ${v.sha.slice(0, 7)}`} on:click={() => ask(v)}>Aplicar</button>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</section>

<style>
  .versions { padding: 16px; border-radius: 14px; display: flex; flex-direction: column; gap: 12px; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
  .head h3 { margin: 0; font-size: 15px; display: flex; align-items: center; gap: 8px; }
  .nav { display: flex; gap: 8px; }
  .muted { margin: 0; font-size: 12.5px; color: var(--vl-text-muted); }
  .msg { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
  .msg.ok { color: var(--vl-green); }
  .msg.warn { color: var(--vl-amber); }
  .msg.error { color: var(--vl-red); }
  .confirm { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 12px; border-radius: 10px; border: 1px solid var(--vl-border-strong); background: var(--vl-surface-hover); }
  .confirm p { margin: 0; font-size: 13px; flex: 1 1 240px; }
  .risk { flex: 1 1 100%; display: flex; flex-direction: column; gap: 8px; min-width: 0; font-size: 13px; overflow-wrap: anywhere; }
  .risk p { flex: none; }
  .risk label { display: flex; align-items: center; gap: 8px; cursor: pointer; }
  .list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; max-height: 340px; overflow-y: auto; }
  .row { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 8px 10px; border-radius: 10px; background: var(--vl-inset); border: 1px solid var(--vl-border); }
  .row.current { border-color: var(--vl-green); }
  .info { min-width: 0; }
  .subject { font-size: 13px; font-weight: 600; overflow-wrap: anywhere; }
  .meta { font-size: 11.5px; color: var(--vl-text-muted); margin-top: 2px; }
</style>
