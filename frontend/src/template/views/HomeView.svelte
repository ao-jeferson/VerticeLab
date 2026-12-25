<script>
  import {
    Cpu,
    MemoryStick,
    ArrowLeftRight,
    Clock,
    RefreshCw,
    Plus,
    ExternalLink,
    MoreVertical,
    Image,
    Cloud,
    FileText,
    Play,
    Shield,
    Home,
    Database,
    HardDrive,
    CheckCircle2,
    ArrowRight,
  } from 'lucide-svelte';

  const kpis = [
    { label: 'CPU', value: '12%', sub: 'i5-8265U · 4 núcleos', pct: 12, icon: Cpu },
    { label: 'MEMÓRIA', value: '7,4 GB', sub: 'de 16 GB · 46% em uso', pct: 46, icon: MemoryStick },
    { label: 'REDE', value: '38 Mb/s', sub: '↓ 32 · ↑ 6 Mb/s', pct: 38, icon: ArrowLeftRight },
    { label: 'UPTIME', value: '18 dias', sub: 'desde 25 out · Estável', pct: 95, icon: Clock },
  ];

  const apps = [
    { name: 'Immich', desc: 'Fotos e vídeos da família', url: 'fotos.verticelab.local', icon: Image, color: '#e11d48' },
    { name: 'Nextcloud', desc: 'Ficheiros, contactos e calendário', url: 'nuvem.verticelab.local', icon: Cloud, color: '#0284c7' },
    { name: 'Paperless', desc: 'Documentos digitalizados (ngx)', url: 'papel.verticelab.local', icon: FileText, color: '#16a34a' },
    { name: 'Jellyfin', desc: 'Filmes, séries e música', url: 'media.verticelab.local', icon: Play, color: '#7c3aed' },
    { name: 'Vaultwarden', desc: 'Cofre de palavras-passe', url: 'cofre.verticelab.local', icon: Shield, color: '#2563eb' },
    { name: 'Homepage', desc: 'Portal e marcadores', url: 'inicio.verticelab.local', icon: Home, color: '#d97706' },
  ];
</script>

<section class="page">
  <div class="page-header">
    <div>
      <h1>Início</h1>
      <p>Bem-vindo de volta. Tudo a funcionar como esperado.</p>
    </div>
    <div class="header-actions">
      <button class="vl-btn"><RefreshCw size={14} /> Atualizar</button>
      <button class="vl-btn vl-btn-primary"><Plus size={14} /> Novo atalho</button>
    </div>
  </div>

  <div class="kpi-grid">
    {#each kpis as kpi}
      <div class="kpi-card vl-glass">
        <div class="kpi-top">
          <svelte:component this={kpi.icon} size={18} />
          <span class="kpi-label">{kpi.label}</span>
        </div>
        <div class="kpi-value">{kpi.value}</div>
        <div class="kpi-sub">{kpi.sub}</div>
        <div class="kpi-bar">
          <div class="kpi-bar-fill" style="width: {kpi.pct}%"></div>
        </div>
      </div>
    {/each}
  </div>

  <div class="section-head">
    <h2>Aplicações</h2>
    <span class="link-muted">Ver todas <ArrowRight size={14} /></span>
  </div>

  <div class="apps-grid">
    {#each apps as app}
      <div class="app-card vl-glass">
        <div class="app-top">
          <div class="app-icon" style="background: {app.color}22; color: {app.color}">
            <svelte:component this={app.icon} size={20} />
          </div>
          <div class="app-status">
            <span class="vl-dot vl-dot-green"></span>
            <span>Online</span>
            <MoreVertical size={14} />
          </div>
        </div>
        <div class="app-name">{app.name}</div>
        <div class="app-desc">{app.desc}</div>
        <div class="app-url">
          <span>{app.url}</span>
          <ExternalLink size={13} />
        </div>
      </div>
    {/each}
  </div>

  <div class="bottom-grid">
    <div class="bottom-card vl-glass install-card">
      <div class="install-icon"><Plus size={22} /></div>
      <div class="install-title">Instalar app</div>
      <div class="install-sub">Procurar na Loja ou adicionar Docker</div>
      <span class="link-accent">Explorar loja <ArrowRight size={14} /></span>
    </div>

    <div class="bottom-card vl-glass">
      <div class="card-head">
        <span class="card-title"><Database size={16} /> Backup</span>
        <span class="vl-badge vl-badge-green">Concluído</span>
      </div>
      <div class="backup-main">Backup ontem</div>
      <div class="backup-meta">12 nov, 03:00 · 184 GB</div>
      <div class="restore-pill">
        <CheckCircle2 size={15} />
        <div>
          <div class="restore-title">Restore testado</div>
          <div class="restore-sub">há 6 dias · OK</div>
        </div>
      </div>
      <div class="card-foot">Próximo: amanhã, 03:00</div>
    </div>

    <div class="bottom-card vl-glass">
      <div class="card-head">
        <span class="card-title"><HardDrive size={16} /> Armazenamento</span>
        <span class="card-meta">38% livre · 1,2 TB</span>
      </div>
      <div class="storage-body">
        <div class="donut">
          <div class="donut-inner">
            <strong>68%</strong>
            <span>usado</span>
          </div>
        </div>
        <div class="storage-list">
          <div><span class="dot red"></span> Sistema <b>42 GB</b></div>
          <div><span class="dot blue"></span> Apps <b>118 GB</b></div>
          <div><span class="dot gray"></span> Dados <b>1,1 TB</b></div>
          <div><span class="dot muted"></span> Backups <b>312 GB</b></div>
        </div>
      </div>
      <div class="card-foot">1,6 TB de 2,4 TB</div>
    </div>
  </div>
</section>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }

  .page-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }

  .page-header h1 {
    margin: 0;
    font-size: 24px;
    font-weight: 700;
  }

  .page-header p {
    margin: 4px 0 0;
    font-size: 13px;
    color: var(--vl-text-muted);
  }

  .header-actions {
    display: flex;
    gap: 8px;
  }

  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
  }

  .kpi-card {
    padding: 16px;
    border-radius: 14px;
  }

  .kpi-top {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--vl-text-muted);
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: 0.04em;
  }

  .kpi-value {
    font-size: 26px;
    font-weight: 700;
    margin: 8px 0 2px;
  }

  .kpi-sub {
    font-size: 12px;
    color: var(--vl-text-dim);
    margin-bottom: 10px;
  }

  .kpi-bar {
    height: 4px;
    border-radius: 99px;
    background: var(--vl-border);
    overflow: hidden;
  }

  .kpi-bar-fill {
    height: 100%;
    background: var(--vl-accent);
  }

  .section-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .section-head h2 {
    margin: 0;
    font-size: 16px;
    font-weight: 600;
  }

  .link-muted,
  .link-accent {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 13px;
    cursor: pointer;
  }

  .link-muted {
    color: var(--vl-text-muted);
  }

  .link-accent {
    color: var(--vl-accent);
    font-weight: 500;
  }

  .apps-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
  }

  .app-card {
    padding: 16px;
    border-radius: 14px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .app-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .app-icon {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .app-status {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--vl-green);
  }

  .app-name {
    font-size: 15px;
    font-weight: 600;
  }

  .app-desc {
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .app-url {
    margin-top: 4px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 7px 10px;
    border-radius: 8px;
    background: rgba(0, 0, 0, 0.14);
    border: 1px solid var(--vl-border);
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .bottom-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
  }

  .bottom-card {
    padding: 16px;
    border-radius: 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .install-card {
    align-items: center;
    justify-content: center;
    text-align: center;
    border-style: dashed;
  }

  .install-icon {
    width: 44px;
    height: 44px;
    border-radius: 50%;
    border: 1px solid var(--vl-accent);
    color: var(--vl-accent);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .install-title {
    font-weight: 600;
    font-size: 15px;
  }

  .install-sub {
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .card-title {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-weight: 600;
    font-size: 14px;
  }

  .card-meta {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .backup-main {
    font-size: 18px;
    font-weight: 700;
  }

  .backup-meta {
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .restore-pill {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px;
    border-radius: 10px;
    background: var(--vl-green-soft);
    color: var(--vl-green);
  }

  .restore-title {
    font-size: 13px;
    font-weight: 600;
  }

  .restore-sub {
    font-size: 11.5px;
    opacity: 0.85;
  }

  .card-foot {
    font-size: 12px;
    color: var(--vl-text-dim);
    margin-top: auto;
  }

  .storage-body {
    display: flex;
    align-items: center;
    gap: 16px;
  }

  .donut {
    width: 82px;
    height: 82px;
    border-radius: 50%;
    background: conic-gradient(var(--vl-accent) 0% 68%, var(--vl-border) 68% 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .donut-inner {
    width: 60px;
    height: 60px;
    border-radius: 50%;
    background: var(--vl-surface-solid);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    font-size: 11px;
  }

  .storage-list {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 12px;
  }

  .storage-list div {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .storage-list b {
    margin-left: auto;
  }

  .dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
  }
  .dot.red { background: var(--vl-accent); }
  .dot.blue { background: var(--vl-blue); }
  .dot.gray { background: var(--vl-text-muted); }
  .dot.muted { background: var(--vl-text-dim); }

  @media (max-width: 1100px) {
    .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .apps-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .bottom-grid { grid-template-columns: 1fr; }
  }
</style>
