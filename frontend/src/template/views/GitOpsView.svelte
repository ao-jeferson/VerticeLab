<script>
  import { GitPullRequest, FolderGit2, AlertTriangle, ArrowLeft, ArrowRight } from 'lucide-svelte';
  import { readable } from 'svelte/store';
  import { apps, appGitops } from '../../lib/live.js';
  import { api, apiPost } from '../../lib/api.js';

  let chosen = null;
  $: selected = chosen ?? $apps.data?.apps?.[0]?.name ?? null;
  $: detail = selected ? appGitops(selected) : readable({ data: null, error: null, loading: false });

  // Versões do app: cada uma é um commit em App/<app>/docker-compose.yml.
  let versions = null, versionsError = '', versionMsg = '', versionBusy = false;
  $: if (selected) { versionMsg = ''; loadVersions(selected); }

  async function loadVersions(name) {
    versions = null; versionsError = '';
    try {
      const r = await api(`/api/apps/${encodeURIComponent(name)}/versions`);
      if (name === selected) versions = r;
    } catch (e) {
      if (name !== selected) return;
      versionsError = e.status === 404 ? 'App sem histórico no Git.'
        : e.status === 409 ? 'Repositório GitOps ainda não configurado.'
        : 'Não foi possível ler as versões deste app.';
    }
  }

  async function moveVersion(direction) {
    const forward = direction === 'forward';
    const msg = `${forward ? 'Avançar' : 'Voltar'} ${selected} para a versão ${forward ? 'seguinte' : 'anterior'}? Isso cria um commit novo no Git e envia ao Komodo.`;
    if (!confirm(msg)) return;
    await runVersion(() => apiPost(`/api/apps/${encodeURIComponent(selected)}/history/${direction}`, {}));
  }

  async function applyVersion(sha) {
    if (!confirm(`Aplicar a versão ${sha.slice(0, 7)} de ${selected}? Isso cria um commit novo no Git e envia ao Komodo.`)) return;
    await runVersion(() => apiPost(`/api/apps/${encodeURIComponent(selected)}/versions/${sha}/apply`, {}));
  }

  async function runVersion(action) {
    const app = selected;
    versionBusy = true; versionMsg = '';
    try {
      const r = await action();
      versionMsg = r.message;
    } catch (e) {
      versionMsg = e.message;
    } finally {
      versionBusy = false;
    }
    if (app === selected) await loadVersions(app);
  }
  $: d = $detail.data;
  $: runtime = d?.runtime ?? null;
  $: drift = d?.drift ?? null;
  $: commits = d?.timeline?.commits ?? [];
  $: activity = d?.timeline?.activity ?? [];
  $: timeline = [
    ...activity.map((a) => ({ title: a.action, tag: '', meta: a.detail, time: a.time, ok: true })),
    ...commits.map((c) => ({ title: `Commit ${c.hash}`, tag: '', meta: `${c.message} · ${c.author}`, time: c.date, ok: true })),
  ];
  $: lastDeploy = d?.last_deploy ?? null;
</script>

<section class="page">
  {#if !$apps.data}
    <p class="muted">{$apps.error ? `Não foi possível listar os apps: ${$apps.error}` : 'Carregando apps…'}</p>
  {:else if !selected}
    <p class="muted">Nenhum app encontrado: nem apps no repositório GitOps, nem projetos Compose rodando.</p>
  {:else}
    <div class="app-hero vl-glass">
      <div class="hero-left">
        <div class="hero-icon"><FolderGit2 size={24} /></div>
        <div>
          <div class="hero-title">
            <h1>{selected}</h1>
            {#if runtime}
              <span class="vl-badge {runtime.status === 'running' ? 'vl-badge-green' : ''}">{runtime.status}</span>
            {:else}
              <span class="vl-badge">não está rodando</span>
            {/if}
          </div>
          <p>{d?.git?.app_path ?? ''}{d?.git?.branch ? ` · branch ${d.git.branch}` : ''}</p>
        </div>
      </div>
      <div class="hero-actions">
        <select class="vl-input" bind:value={chosen}>
          {#each $apps.data.apps as a}
            <option value={a.name}>{a.name}{a.source === 'docker' ? ' (sem repositório)' : ''}</option>
          {/each}
        </select>
      </div>
    </div>

    <div class="meta-grid">
      <div class="meta-card vl-glass">
        <div class="meta-label">ROTA</div>
        <div class="meta-value">{runtime?.url || '—'}</div>
        <div class="meta-sub">{runtime?.networks?.join(', ') || 'sem rede'}</div>
      </div>
      <div class="meta-card vl-glass">
        <div class="meta-label">COMMIT</div>
        <div class="meta-value">{d?.git?.last_commit?.hash ?? '—'}</div>
        <div class="meta-sub">{d?.git?.last_commit?.message ?? (d?.git?.app_exists ? 'Sem commits nesta pasta' : 'App ausente no repositório')}</div>
      </div>
      <div class="meta-card vl-glass">
        <div class="meta-label">BRANCH</div>
        <div class="meta-value">{d?.git?.branch ?? '—'}</div>
        <div class="meta-sub">{d?.git?.synced ? 'sincronizado' : 'repositório não sincronizado'}</div>
      </div>
      <div class="meta-card vl-glass">
        <div class="meta-label">ÚLTIMO DEPLOY</div>
        <div class="meta-value">{lastDeploy?.time ?? '—'}</div>
        <div class="meta-sub">{lastDeploy?.detail ?? 'Nenhum deploy registrado nesta sessão'}</div>
      </div>
      <div class="meta-card vl-glass">
        <div class="meta-label">IMAGEM</div>
        <div class="meta-value">{runtime?.image ?? '—'}</div>
        <div class="meta-sub">{runtime ? `container ${runtime.name}` : 'sem container'}</div>
      </div>
      <div class="meta-card vl-glass">
        <div class="meta-label">DRIFT</div>
        <div class="meta-value">{drift?.state ?? '—'}</div>
        <div class="meta-sub">{drift?.reason || (drift?.state === 'ok' ? 'Container igual ao Git' : '')}</div>
      </div>
    </div>

    {#if drift?.state === 'drift'}
      <div class="drift-banner vl-glass">
        <div class="drift-left">
          <AlertTriangle size={20} color="var(--vl-amber)" />
          <div>
            <div class="drift-title">Drift detectado em {selected}</div>
            <div class="drift-sub">
              {#each drift.items as it}
                {it.field}: Git <b>{it.git}</b> ≠ execução <b>{it.running}</b>.
              {/each}
            </div>
          </div>
        </div>
      </div>
    {/if}

    {#if d?.git?.error}
      <p class="muted">Erro ao ler o Git: {d.git.error}</p>
    {/if}

    <div class="split-grid">
      <div class="panel vl-glass">
        <div class="panel-head">
          <h3>Linha do tempo</h3>
          <span class="panel-meta">Commits no Git e ações registradas</span>
        </div>
        <div class="timeline">
          {#each timeline as item}
            <div class="tl-item">
              <span class="tl-dot" class:ok={item.ok}></span>
              <div class="tl-body">
                <div class="tl-top">
                  <strong>{item.title}</strong>
                  <span class="tl-time">{item.time}</span>
                </div>
                <div class="tl-meta">{item.meta}</div>
              </div>
            </div>
          {:else}
            <p class="muted">Sem histórico para este app.</p>
          {/each}
        </div>
      </div>

      <div class="panel vl-glass">
        <div class="panel-head">
          <h3>Recursos</h3>
          <span class="panel-meta">Containers do app</span>
        </div>
        <div class="res-list">
          {#if runtime}
            <div class="res-item">
              <div>
                <div class="res-name">{runtime.name}</div>
                <div class="res-desc">{runtime.image}</div>
              </div>
              <span class="vl-badge {runtime.status === 'running' ? 'vl-badge-green' : ''}">{runtime.status}</span>
            </div>
          {:else}
            <p class="muted">Nenhum container encontrado para {selected}.</p>
          {/if}
        </div>
      </div>
    </div>

    <div class="panel vl-glass">
      <div class="panel-head">
        <h3>Versões</h3>
        <span class="panel-meta">Cada versão é um commit no Git. Voltar ou aplicar cria um commit novo.</span>
      </div>
      {#if versionsError}
        <p class="muted">{versionsError}</p>
      {:else if !versions}
        <p class="muted">Carregando versões…</p>
      {:else}
        <div class="version-actions">
          <button class="vl-btn vl-btn-secondary" disabled={!versions.can_back || versionBusy} on:click={() => moveVersion('back')}>
            <ArrowLeft size={14} /> Voltar
          </button>
          <button class="vl-btn vl-btn-secondary" disabled={!versions.can_forward || versionBusy} on:click={() => moveVersion('forward')}>
            Avançar <ArrowRight size={14} />
          </button>
        </div>
        {#if versionMsg}
          <p class="version-msg" role="status">{versionMsg}</p>
        {/if}
        <ul class="version-list">
          {#each versions.versions as v (v.sha)}
            <li class="version-item" class:current={v.current}>
              <div class="version-text">
                <code>{v.sha.slice(0, 7)}</code>
                <strong>{v.subject}</strong>
                <div class="tl-meta">{v.at}{v.current ? ' · versão atual' : ''}</div>
              </div>
              {#if !v.current}
                <button class="vl-btn vl-btn-ghost vl-btn-sm" disabled={versionBusy} on:click={() => applyVersion(v.sha)}>Aplicar</button>
              {/if}
            </li>
          {/each}
        </ul>
      {/if}
    </div>
  {/if}
</section>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .app-hero {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 16px 20px;
    border-radius: 14px;
    gap: 12px;
    flex-wrap: wrap;
  }

  .hero-left {
    display: flex;
    align-items: center;
    gap: 14px;
  }

  .hero-icon {
    width: 46px;
    height: 46px;
    border-radius: 12px;
    background: var(--vl-accent-soft);
    color: var(--vl-accent);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .hero-title {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .hero-title h1 {
    margin: 0;
    font-size: 20px;
  }

  .hero-left p {
    margin: 3px 0 0;
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .hero-actions {
    display: flex;
    gap: 8px;
  }

  .meta-grid {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 12px;
  }

  .meta-card {
    padding: 14px;
    border-radius: 12px;
  }

  .meta-label {
    font-size: 10.5px;
    font-weight: 600;
    color: var(--vl-text-dim);
    letter-spacing: 0.05em;
  }

  .meta-value {
    font-size: 15px;
    font-weight: 700;
    margin: 6px 0 3px;
  }

  .meta-sub {
    font-size: 11px;
    color: var(--vl-text-muted);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .drift-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 14px 18px;
    border-radius: 12px;
    border-color: rgba(245, 158, 11, 0.35);
    background: rgba(245, 158, 11, 0.08);
    gap: 12px;
  }

  .drift-left {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .drift-title {
    font-size: 13.5px;
    font-weight: 600;
    color: var(--vl-amber);
  }

  .drift-sub {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .split-grid {
    display: grid;
    grid-template-columns: 1.4fr 1fr;
    gap: 14px;
  }

  .panel {
    padding: 16px;
    border-radius: 14px;
  }

  .panel-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 14px;
  }

  .panel-head h3 {
    margin: 0;
    font-size: 15px;
  }

  .panel-meta {
    font-size: 12px;
    color: var(--vl-text-dim);
  }

  .timeline {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }

  .tl-item {
    display: flex;
    gap: 12px;
  }

  .tl-dot {
    width: 10px;
    height: 10px;
    border-radius: 50%;
    background: var(--vl-text-dim);
    margin-top: 5px;
    flex-shrink: 0;
  }

  .tl-dot.ok {
    background: var(--vl-green);
  }

  .tl-body {
    flex: 1;
  }

  .tl-top {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 13.5px;
  }

  .tl-time {
    margin-left: auto;
    font-size: 11.5px;
    color: var(--vl-text-dim);
  }

  .tl-meta {
    font-size: 12px;
    color: var(--vl-text-muted);
    margin-top: 2px;
  }

  .res-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .res-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 10px;
    border-radius: 10px;
    background: rgba(0, 0, 0, 0.12);
    border: 1px solid var(--vl-border);
  }

  .res-name {
    font-size: 13px;
    font-weight: 600;
  }

  .res-desc {
    font-size: 11.5px;
    color: var(--vl-text-muted);
  }

  .version-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  .version-msg {
    margin: 0;
    font-size: 13px;
    color: var(--vl-text-muted);
  }

  .version-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .version-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid var(--vl-border, rgba(255, 255, 255, 0.08));
  }

  .version-item.current {
    border-color: var(--vl-accent);
  }

  .version-text {
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  @media (max-width: 1200px) {
    .meta-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .split-grid { grid-template-columns: 1fr; }
  }
</style>
