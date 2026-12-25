<script>
  import {
    GitBranch,
    GitCommit,
    GitPullRequest,
    RotateCcw,
    FileDiff,
    AlertTriangle,
    CheckCircle2,
    ExternalLink,
    Copy,
    FolderGit2,
    Server,
  } from 'lucide-svelte';

  const metaCards = [
    { label: 'ROTA', value: 'fotos.dominio', sub: 'Traefik · ativo' },
    { label: 'COMMIT', value: 'a3f9c1e', sub: 'apps/immich/kustomization.yaml' },
    { label: 'BRANCH', value: 'main', sub: 'origin/main · sincronizado' },
    { label: 'ÚLTIMO DEPLOY', value: 'há 18 min', sub: 'Hoje, 14:32 · 42s' },
    { label: 'HEALTHCHECK', value: '200 OK', sub: '42 ms · /api/server/ping' },
    { label: 'BACKUP STATUS', value: 'Sucesso', sub: 'Hoje, 03:00 · 1,2 TB' },
  ];

  const timeline = [
    { title: 'Deploy concluído', tag: 'v1.118.0', meta: 'a3f9c1e · apps/immich · 42s · 3 recursos aplicados', time: 'há 18 min', ok: true },
    { title: 'Commit a3f9c1e', tag: '', meta: 'chore(immich): bump image to v1.118.0 · @thiago', time: 'há 18 min', ok: true },
    { title: 'Deploy concluído', tag: 'v1.117.1', meta: '8b2e41a · apps/immich · 38s · 2 recursos aplicados', time: 'ontem, 21:14', ok: true },
    { title: 'Rollback executado', tag: '', meta: 'para 7c1d9f0 · Solicitado por @thiago', time: '12 de mai, 18:40', ok: false },
  ];

  const resources = [
    { name: 'immich-server', desc: 'Deployment · 1/1 · 284 MiB', status: 'Running' },
    { name: 'immich-web', desc: 'Deployment · 1/1 · 96 MiB', status: 'Running' },
    { name: 'immich-redis', desc: 'StatefulSet · 1/1 · 64 MiB', status: 'Running' },
    { name: 'immich-db', desc: 'PostgreSQL 16 · PVC 40 GiB', status: 'Running' },
    { name: 'immich-proxy', desc: 'Service · fotos.dominio', status: 'Healthy' },
  ];
</script>

<section class="page">
  <div class="app-hero vl-glass">
    <div class="hero-left">
      <div class="hero-icon"><FolderGit2 size={24} /></div>
      <div>
        <div class="hero-title">
          <h1>Immich</h1>
          <span class="vl-badge vl-badge-green">Healthy</span>
        </div>
        <p>Self-hosted photo management · v1.118.0 · Atualizado há 4 min</p>
      </div>
    </div>
    <div class="hero-actions">
      <button class="vl-btn"><FileDiff size={14} /> Ver diff</button>
      <button class="vl-btn"><RotateCcw size={14} /> Rollback</button>
      <button class="vl-btn vl-btn-primary"><GitPullRequest size={14} /> Atualizar via PR</button>
    </div>
  </div>

  <div class="meta-grid">
    {#each metaCards as card}
      <div class="meta-card vl-glass">
        <div class="meta-label">{card.label}</div>
        <div class="meta-value">{card.value}</div>
        <div class="meta-sub">{card.sub}</div>
      </div>
    {/each}
  </div>

  <div class="drift-banner vl-glass">
    <div class="drift-left">
      <AlertTriangle size={20} color="var(--vl-amber)" />
      <div>
        <div class="drift-title">Drift detectado: Nextcloud difere do Git</div>
        <div class="drift-sub">O estado atual no cluster diverge do manifesto em main. Nenhum deploy foi aplicado automaticamente.</div>
      </div>
    </div>
    <button class="vl-btn">Comparar</button>
  </div>

  <div class="split-grid">
    <div class="panel vl-glass">
      <div class="panel-head">
        <h3>Linha do tempo</h3>
        <span class="panel-meta">Commits e deploys</span>
      </div>
      <div class="timeline">
        {#each timeline as item}
          <div class="tl-item">
            <span class="tl-dot" class:ok={item.ok}></span>
            <div class="tl-body">
              <div class="tl-top">
                <strong>{item.title}</strong>
                {#if item.tag}<span class="vl-badge vl-badge-green">{item.tag}</span>{/if}
                <span class="tl-time">{item.time}</span>
              </div>
              <div class="tl-meta">{item.meta}</div>
            </div>
          </div>
        {/each}
      </div>
    </div>

    <div class="panel vl-glass">
      <div class="panel-head">
        <h3>Recursos</h3>
        <span class="panel-meta">Cluster homelab-01</span>
      </div>
      <div class="res-list">
        {#each resources as res}
          <div class="res-item">
            <div>
              <div class="res-name">{res.name}</div>
              <div class="res-desc">{res.desc}</div>
            </div>
            <span class="vl-badge vl-badge-green">{res.status}</span>
          </div>
        {/each}
      </div>
    </div>
  </div>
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

  @media (max-width: 1200px) {
    .meta-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .split-grid { grid-template-columns: 1fr; }
  }
</style>
