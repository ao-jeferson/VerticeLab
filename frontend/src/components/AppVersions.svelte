<script>
  // Versões do docker-compose.yml de um app. Aplicar uma versão cria um commit novo e pede o deploy ao Komodo,
  // por isso toda troca passa por uma confirmação que mostra a versão de destino.
  // Monte dentro de {#key name}: o estado pertence a um único app.
  import { onDestroy, onMount } from 'svelte';
  import { Undo2, Redo2, RefreshCw, History } from 'lucide-svelte';
  import { api, apiPost } from '../lib/api.js';
  import { me, appGitops } from '../lib/live.js';
  import { neighbors, resultTone, historyError, formatWhen, shortDigest } from '../lib/versions.js';
  import { deployResult, waitDeploy } from '../lib/deploy.js';
  import { publishTone } from '../lib/store-install.js';
  import ComposeDiff from './ComposeDiff.svelte';
  import Loading from './Loading.svelte';

  export let name;

  let history = null;
  let error = '';
  let pending = null;
  let accepted = false; // confirmação de perda de dados, pedida quando a versão traz data_risk
  let opened = ''; // versão com os detalhes abertos
  let shown = ''; // versão com a diferença aberta na lista
  const diffs = new Map(); // sha -> promessa; limpo quando a versão atual muda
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

  function diffOf(sha) {
    if (!diffs.has(sha)) diffs.set(sha, api(`/api/apps/${encodeURIComponent(name)}/diff?commit=${sha}&to_apply=true`).then((r) => r.diff));
    return diffs.get(sha);
  }

  function ask(version) {
    shown = '';
    pending = version;
    accepted = false;
    msg = '';
  }

  // Aplica pelo SHA também em Voltar/Avançar: garante que vai ao ar a versão confirmada,
  // mesmo que outra publicação tenha entrado no Git depois que a lista foi lida.
  async function apply() {
    busy = true; msg = '';
    try {
      const again = pending.current;
      const r = await apiPost(again ? `/api/apps/${encodeURIComponent(name)}/redeploy` : `${base}/${pending.sha}/apply`, { accept_data_loss: accepted });
      const deploy = r.update_id ? await waitDeploy(r.update_id, () => alive) : null;
      if (deploy) {
        const done = deployResult(r, deploy, name);
        msg = deploy.state === 'ok' ? again ? `${name} reaplicado.` : r.message.replace(', enviada ao Komodo.', ', já instalada.')
          : again && deploy.state === 'failed' ? `Não foi possível reaplicar ${name}. ${deploy.error}` : done.message;
        tone = publishTone(done);
      } else { msg = r.message; tone = resultTone(r); }
    } catch (e) { msg = e.message; tone = 'error'; }
    pending = null;
    diffs.clear();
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
        <button class="vl-btn vl-btn-sm" disabled={locked || !targets.back} on:click={() => ask(targets.back)}><Undo2 size={14} /> Voltar</button>
        <button class="vl-btn vl-btn-sm" disabled={locked || !targets.forward} on:click={() => ask(targets.forward)}><Redo2 size={14} /> Avançar</button>
      </div>
    {/if}
  </div>

  {#if msg}<p class="msg {tone}" role={tone === 'error' ? 'alert' : 'status'}>{msg}</p>{/if}

  {#if pending}
    <div class="confirm" role="group" aria-label="Confirmar troca de versão">
      {#if pending.current}
        <p>Reaplicar <strong>{name}</strong> como está no Git? O app pode ficar fora do ar por alguns segundos.</p>
      {:else if pending.pinned}<p>Voltar a atualizar <strong>{name}</strong>? A imagem exata sai do arquivo e o app volta a seguir a tag, com a versão mais nova dela. Essa versão pode alterar os dados: faça um backup antes.</p>
      {:else}<p>Aplicar a versão <code>{pending.sha.slice(0, 7)}</code> de {formatWhen(pending.at)} em <strong>{name}</strong>? Isso cria um commit novo no Git e pede o deploy ao Komodo.</p>{/if}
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
      {#if !pending.current}<div class="diff">
        <small>O que muda no docker-compose.yml</small>
        {#await diffOf(pending.sha)}<Loading text="Comparando…" />{:then diff}<ComposeDiff {diff} />{:catch e}<p class="muted">Não foi possível comparar: {e.message}</p>{/await}
      </div>{/if}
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
      {#each history.versions as v, i (v.sha)}
        <li class="row" class:current={v.current} aria-current={v.current ? 'true' : undefined}>
          <div class="info">
            <div class="subject">{v.subject}</div>
            <div class="meta"><code>{v.sha.slice(0, 7)}</code> · {formatWhen(v.at, undefined, true)} · por {v.by} · {v.origin}</div>
            <div class="meta">{v.images.map((i) => i.image.split('@')[0]).join(', ')}</div>
          </div>
          <button class="vl-btn vl-btn-sm" type="button" aria-expanded={opened === v.sha} aria-label={`Detalhes da versão ${v.sha.slice(0, 7)}`} on:click={() => (opened = opened === v.sha ? '' : v.sha)}>Detalhes</button>
          {#if v.current}
            <div class="nav">
              <span class="vl-badge vl-badge-green">atual</span>
              {#if isAdmin}<button class="vl-btn vl-btn-sm" disabled={busy} title="Pede de novo o deploy desta versão" on:click={() => ask(v)}><RefreshCw size={13} /> Reaplicar</button>{/if}
            </div>
          {:else}
            <div class="nav">
              {#if v.pinned}<span class="vl-badge vl-badge-amber">imagem fixa</span>{/if}
              {#if isAdmin}<button class="vl-btn vl-btn-sm" aria-expanded={shown === v.sha} aria-label={`Comparar a versão ${v.sha.slice(0, 7)} com a atual`} on:click={() => (shown = shown === v.sha ? '' : v.sha)}>Comparar</button>{/if}
              <button class="vl-btn vl-btn-sm" disabled={locked} aria-label={v.pinned ? undefined : `Aplicar a versão ${v.sha.slice(0, 7)}`} on:click={() => ask(v)}>{v.pinned ? 'Voltar a atualizar' : 'Aplicar'}</button>
            </div>
          {/if}
          {#if opened === v.sha}
            <dl class="detail">
              <div><dt>Publicada em</dt><dd>{formatWhen(v.at, undefined, true)}</dd></div>
              <div><dt>Por</dt><dd>{v.by}</dd></div>
              <div><dt>Origem</dt><dd>{v.origin}</dd></div>
              <div><dt>Commit</dt><dd><code>{v.sha}</code></dd></div>
              <div class="full"><dt>{v.current ? 'Itens desta versão' : 'Vai entrar com esta versão'}</dt><dd>
                <ul>{#each v.images as i}<li><strong>{i.service}</strong> <code>{i.image.split('@')[0]}</code> <small>{i.digest ? shortDigest(i.digest) : 'digest não registrado'}</small></li>{/each}</ul></dd></div>
              <div class="full"><dt>Instalado agora</dt><dd>
                {#if history.running.length}<ul>{#each history.running as i}<li><strong>{i.service}</strong> <code>{i.image}</code> <small>{shortDigest(i.digest)}</small></li>{/each}</ul>{:else}Nada em execução, ou o Docker não respondeu.{/if}</dd></div>
              {#if v.installed}<div class="full"><dt>Instalado antes desta versão</dt><dd>{#if v.installed.length}<ul>{#each v.installed as item}<li><code>{item}</code></li>{/each}</ul>{:else}Nada: foi a primeira instalação.{/if}</dd></div>{/if}
              <div class="full"><dt>O que mudou da versão anterior</dt><dd>{#if v.changes.length}<ul>{#each v.changes as c}<li>{c}</li>{/each}</ul>{:else}{i === history.versions.length - 1 ? 'É a primeira versão.' : 'Só a formatação do arquivo.'}{/if}</dd></div>
            </dl>
          {/if}
          {#if shown === v.sha}
            <div class="diff">
              <small>Da versão atual para esta</small>
              {#await diffOf(v.sha)}<Loading text="Comparando…" />{:then diff}<ComposeDiff {diff} />{:catch e}<p class="muted">Não foi possível comparar: {e.message}</p>{/await}
            </div>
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
  .nav { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .muted { margin: 0; font-size: 13px; color: var(--vl-text-muted); }
  .msg { margin: 0; font-size: 13px; overflow-wrap: anywhere; }
  .msg.ok { color: var(--vl-green); }
  .msg.warn { color: var(--vl-amber); }
  .msg.error { color: var(--vl-red); }
  .confirm { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 12px; border-radius: 10px; border: 1px solid var(--vl-border-strong); background: var(--vl-surface-hover); }
  .confirm p { margin: 0; font-size: 13px; flex: 1 1 240px; }
  .risk { flex: 1 1 100%; display: flex; flex-direction: column; gap: 8px; min-width: 0; font-size: 13px; overflow-wrap: anywhere; }
  .risk p { flex: none; }
  .risk label { display: flex; align-items: center; gap: 8px; cursor: pointer; }
  .list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; max-height: 420px; overflow-y: auto; }
  .diff { flex: 1 1 100%; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
  .diff small { font-size: 12px; color: var(--vl-text-muted); }
  .detail { flex: 1 1 100%; min-width: 0; margin: 0; padding-top: 8px; border-top: 1px solid var(--vl-border); display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr)); gap: 10px; font-size: 13px; }
  .detail .full { grid-column: 1 / -1; }
  .detail dt { font-size: 12px; color: var(--vl-text-muted); }
  .detail dd { margin: 0; overflow-wrap: anywhere; }
  .detail ul { margin: 0; padding-left: 16px; }
  .detail small { color: var(--vl-text-muted); }
  .row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; padding: 8px 10px; border-radius: 10px; background: var(--vl-inset); border: 1px solid var(--vl-border); }
  .row.current { border-color: var(--vl-green); }
  .info { flex: 1 1 160px; min-width: 0; }
  .subject { font-size: 13px; font-weight: 600; overflow-wrap: anywhere; }
  .meta { font-size: 12px; color: var(--vl-text-muted); margin-top: 2px; }
</style>
