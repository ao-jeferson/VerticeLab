<script>
  // Detalhe GitOps de um app, no layout dos mockups 02 (desktop) e 07 (mobile).
  // Todo dado vem de /api/apps/{name}/gitops; campo ausente vira texto explicando a lacuna.
  import { onMount } from 'svelte';
  import { createEventDispatcher } from 'svelte';
  import { api } from '../lib/api.js';
  const dispatch = createEventDispatcher();

  export let name = '';
  export let container = null;
  export let route = null;

  let data = null, loading = true, error = '';
  let diffOpen = false, diffText = '', diffLoading = false, diffError = '';

  async function load() {
    loading = true; error = '';
    try { data = await api(`/api/apps/${encodeURIComponent(name)}/gitops`); }
    catch (e) { error = 'Não foi possível ler o estado GitOps deste app agora.'; }
    finally { loading = false; }
  }
  onMount(load);
  $: if (name) load();

  async function toggleDiff() {
    diffOpen = !diffOpen;
    const hash = data?.git?.last_commit?.hash;
    if (!diffOpen || !hash || diffText) return;
    diffLoading = true; diffError = '';
    try { diffText = (await api(`/api/apps/${encodeURIComponent(name)}/diff?commit=${hash}`)).diff || '(sem alterações neste app)'; }
    catch (e) { diffError = 'Diff indisponível: o repositório GitOps ainda não foi sincronizado.'; }
    finally { diffLoading = false; }
  }

  // Ações de container: a API recusa parar/reiniciar serviços da plataforma (409) e mostra o motivo.
  let actionBusy = false, actionMsg = '', actionOk = true;
  async function containerAction(action) {
    if (action !== 'start') {
      const verb = action === 'stop' ? 'Parar' : 'Reiniciar';
      if (!confirm(`${verb} o container ${name}? Serviços que dependem dele ficarão indisponíveis até voltar.`)) return;
    }
    actionBusy = true; actionMsg = '';
    try {
      const r = await fetch(`/api/containers/${encodeURIComponent(name)}/action?action=${action}`, { method: 'POST', credentials: 'same-origin' });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.detail || `Ação recusada (HTTP ${r.status}).`);
      actionOk = true; actionMsg = body.message || 'Ação executada.';
      dispatch('changed');
      await load();
    } catch (e) { actionOk = false; actionMsg = e.message; }
    finally { actionBusy = false; }
  }

  $: running = container?.status === 'running';
  $: statusLabel = !container ? 'Sem container' : running ? 'Healthy' : `Parado (${container.status})`;
  $: driftItems = data?.drift?.items || [];
</script>

<section class="gitops" aria-labelledby="gitops-title">
  <header class="gitops-head">
    <div class="gitops-title">
      <span class="app-mark" aria-hidden="true">{name.charAt(0).toUpperCase()}</span>
      <div>
        <h1 id="gitops-title">{name}</h1>
        <p class="muted">
          <span class="badge" class:ok={running} class:bad={container && !running}>
            <span aria-hidden="true">●</span> {statusLabel}
          </span>
          {#if container?.image} · <code>{container.image}</code>{/if}
        </p>
      </div>
    </div>
    <div class="gitops-actions">
      {#if container}
        {#if running}
          <button class="btn secondary" on:click={() => containerAction('restart')} disabled={actionBusy}>Reiniciar</button>
          <button class="btn secondary" on:click={() => containerAction('stop')} disabled={actionBusy}>Parar</button>
        {:else}
          <button class="btn secondary" on:click={() => containerAction('start')} disabled={actionBusy}>Iniciar</button>
        {/if}
      {/if}
      <button class="btn secondary" on:click={toggleDiff} aria-expanded={diffOpen} disabled={!data?.git?.last_commit}>Ver diff</button>
      <button class="btn secondary" disabled title="Rollback por app ainda não tem API">Rollback</button>
      <button class="btn" disabled title="Atualização via PR por app ainda não tem API">Atualizar via PR</button>
    </div>
  </header>

  {#if actionMsg}<p class:alert={!actionOk} role="status" class="action-msg">{actionMsg}</p>{/if}
  {#if loading}<p aria-live="polite" class="muted">Lendo estado GitOps…</p>{/if}
  {#if error}<div class="alert" role="alert">{error}</div>{/if}

  {#if data}
    <!-- Seis cartões de estado, na ordem do mockup. -->
    <div class="facts-row">
      <article class="panel fact">
        <h3>Rota</h3>
        {#if route?.url || container?.url}<a href={route?.url || container.url} target="_blank" rel="noreferrer">{route?.url || container.url}</a>
        {:else}<p class="muted">Sem rota pública.</p>{/if}
        <p class="muted small">{route ? (route.ok ? 'Respondeu agora' : 'Não respondeu agora') : 'Traefik sem dado'}</p>
      </article>
      <article class="panel fact">
        <h3>Commit</h3>
        {#if data.git.last_commit}<code>{data.git.last_commit.hash}</code><p>{data.git.last_commit.message}</p><p class="muted small">{data.git.last_commit.date} · {data.git.last_commit.author}</p>
        {:else}<p class="muted">{data.git.synced ? 'Sem commit para este app.' : 'Repositório GitOps não sincronizado.'}</p>{/if}
      </article>
      <article class="panel fact">
        <h3>Branch</h3>
        <p><strong>{data.git.branch}</strong></p>
        <p class="muted small">{data.git.synced ? 'Sincronizado com o repositório' : 'Não sincronizado'}</p>
      </article>
      <article class="panel fact">
        <h3>Último deploy</h3>
        {#if data.last_deploy}<p><strong>{data.last_deploy.time}</strong></p><p class="muted small">{data.last_deploy.detail}</p>
        {:else}<p class="muted">Sem registro de deploy nesta sessão do painel.</p>{/if}
      </article>
      <article class="panel fact">
        <h3>Healthcheck</h3>
        <p><span class="badge" class:ok={running} class:bad={container && !running}>{running ? 'Em execução' : container ? container.status : 'Sem dado'}</span></p>
        <p class="muted small">O healthcheck HTTP por app ainda não é medido pela API.</p>
      </article>
      <article class="panel fact">
        <h3>Backup</h3>
        <p><span class="badge">Não configurado</span></p>
        <p class="muted small">{data.backup.message}</p>
      </article>
    </div>

    <!-- Drift: o que difere do Git, com ação explícita. Nunca reconcilia sozinho. -->
    {#if data.drift.state === 'drift'}
      <div class="drift" role="status">
        <div>
          <strong>▲ Drift detectado: {name} difere do Git</strong>
          <p class="muted">O container em execução não bate com o repositório. Nenhum deploy foi aplicado automaticamente.</p>
          <ul class="drift-items">
            {#each driftItems as d}<li><code>{d.field}</code>: Git <code>{d.git}</code> → rodando <code>{d.running}</code></li>{/each}
          </ul>
        </div>
        <button class="btn secondary" on:click={toggleDiff} aria-expanded={diffOpen}>Comparar</button>
      </div>
    {:else if data.drift.state === 'ok'}
      <p class="ok-line" role="status">✓ Sem drift: o container em execução bate com o repositório.</p>
    {:else}
      <p class="muted-line" role="status">Drift não verificado. {data.drift.reason}</p>
    {/if}

    {#if diffOpen}
      <section class="panel diff" aria-label="Diff do último commit do app">
        <h2>Último commit deste app</h2>
        {#if diffLoading}<p class="muted">Carregando diff…</p>
        {:else if diffError}<p class="muted">{diffError}</p>
        {:else if diffText}<pre>{diffText}</pre>
        {:else}<p class="muted">Nenhum commit encontrado para este app.</p>{/if}
      </section>
    {/if}

    <div class="two-col">
      <section class="panel" aria-labelledby="tl-title">
        <div class="section-head"><h2 id="tl-title">Linha do tempo</h2></div>
        {#if data.timeline.commits.length || data.timeline.activity.length}
          <ol class="timeline">
            {#each data.timeline.commits as c}
              <li><strong>Commit</strong> <code>{c.hash}</code> {c.message}<span class="muted small"> · {c.date} · {c.author}</span></li>
            {/each}
            {#each data.timeline.activity as a}
              <li><strong>{a.action}</strong> {a.detail}<span class="muted small"> · {a.time}</span></li>
            {/each}
          </ol>
        {:else}
          <p class="muted">{data.git.synced ? 'Nenhum commit nem ação registrada para este app.' : 'Sem histórico: o repositório GitOps ainda não foi sincronizado.'}</p>
        {/if}
      </section>

      <section class="panel" aria-labelledby="git-title">
        <div class="section-head"><h2 id="git-title">Git</h2><span class="muted">{data.git.branch}</span></div>
        <p class="muted small">Caminho da stack: <code>{data.git.stack_path}</code></p>
        {#if data.git.stack_exists}<p class="ok-line">✓ Stack presente no repositório</p>
        {:else}<p class="muted-line">{data.drift.reason || 'Stack ausente no repositório.'}</p>{/if}
        {#if data.git.error}<p class="muted small">{data.git.error}</p>{/if}
        {#if container?.networks?.length}
          <h3>Redes Docker</h3>
          <p class="small">{container.networks.join(', ')}</p>
        {/if}
      </section>
    </div>
  {/if}
</section>

<style>
  .gitops-head { display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; align-items: center; margin: 1rem 0; }
  .gitops-title { display: flex; gap: .8rem; align-items: center; }
  .gitops-title h1 { margin: 0; font-size: 1.6rem; }
  .gitops-title p { margin: .2rem 0 0; }
  .app-mark { width: 60px; height: 60px; border-radius: 16px; display: grid; place-items: center; font-weight: 700; font-size: 1.5rem; background: var(--vl-surface-muted); }
  .gitops-actions { display: flex; gap: .5rem; flex-wrap: wrap; }
  .gitops-actions .btn:disabled { opacity: .5; cursor: not-allowed; }
  .badge { display: inline-flex; gap: .3rem; align-items: center; padding: .15rem .55rem; border-radius: 999px; border: 1px solid var(--vl-border); font-size: .8rem; font-weight: 700; }
  .badge.ok { border-color: var(--vl-success, #16a34a); color: var(--vl-success, #16a34a); }
  .badge.bad { border-color: var(--vl-danger, #dc2626); color: var(--vl-danger, #dc2626); }
  .drift { display: flex; justify-content: space-between; gap: 1rem; align-items: center; flex-wrap: wrap; padding: .9rem 1rem; border-radius: 14px; border: 1px solid var(--vl-warning, #d97706); border-left-width: 5px; margin: .8rem 0; }
  .drift-items { margin: .4rem 0 0; padding-left: 1.1rem; }
  .ok-line { color: var(--vl-success, #16a34a); font-weight: 600; }
  .muted-line { color: var(--vl-text-muted); }
  .small { font-size: .85rem; }
  .facts-row { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: .75rem; margin: .8rem 0; }
  @media (max-width: 1180px) { .facts-row { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
  @media (max-width: 760px) { .facts-row { grid-template-columns: 1fr 1fr; } }
  .fact h3 { margin: 0 0 .4rem; font-size: .85rem; text-transform: uppercase; opacity: .75; }
  .fact p { margin: .25rem 0; }
  .fact code { word-break: break-all; font-size: .85rem; }
  .two-col { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); gap: .8rem; }
  .timeline { margin: 0; padding-left: 1.1rem; display: grid; gap: .6rem; }
  .diff pre { white-space: pre-wrap; word-break: break-word; font-size: .8rem; max-height: 320px; overflow: auto; }
  @media (max-width: 760px) {
    .two-col { grid-template-columns: 1fr; }
    .gitops-actions { width: 100%; }
    .gitops-actions .btn { flex: 1; text-align: center; }
  }
</style>
