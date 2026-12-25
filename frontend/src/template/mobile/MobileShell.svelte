<script>
  import {
    Bell,
    Settings,
    Laptop,
    Cpu,
    MemoryStick,
    Thermometer,
    AlertTriangle,
    ChevronRight,
    ChevronLeft,
    MoreHorizontal,
    Home,
    LayoutGrid,
    ShoppingBag,
    Image,
    Cloud,
    FileText,
    Play,
    Shield,
    Database,
    HardDrive,
    GitBranch,
    GitCommit,
    Rocket,
    HeartPulse,
    FileDiff,
    RotateCcw,
    GitPullRequest,
    Monitor,
  } from 'lucide-svelte';
  import { mobileTab, themeState } from '../store.js';

  const services = [
    { name: 'Immich', sub: 'Fotos · v1.108', icon: Image, color: '#e11d48' },
    { name: 'Nextcloud', sub: 'Arquivos · v28.0', icon: Cloud, color: '#0284c7' },
    { name: 'Paperless', sub: 'Docs · v2.12', icon: FileText, color: '#16a34a' },
    { name: 'Jellyfin', sub: 'Mídia · v10.9', icon: Play, color: '#7c3aed' },
    { name: 'Vaultwarden', sub: 'Senhas · v1.31', icon: Shield, color: '#2563eb' },
    { name: 'Homepage', sub: 'Portal · v0.9', icon: Home, color: '#d97706' },
  ];

  const tabs = [
    { id: 'inicio', label: 'Início', icon: Home },
    { id: 'apps', label: 'Apps', icon: LayoutGrid },
    { id: 'loja', label: 'Loja', icon: ShoppingBag },
    { id: 'alertas', label: 'Alertas', icon: Bell, badge: 1 },
    { id: 'mais', label: 'Mais', icon: MoreHorizontal },
  ];

  function exitMobilePreview() {
    themeState.update((s) => ({ ...s, mobilePreview: false }));
  }
</script>

<div class="mobile-shell">
  {#if $mobileTab === 'apps'}
    <header class="m-header">
      <button class="m-icon-btn" on:click={() => mobileTab.set('inicio')}>
        <ChevronLeft size={18} />
      </button>
      <div class="m-brand-center">
        <strong>VerticeLab</strong>
        <span>GITOPS</span>
      </div>
      <button class="m-icon-btn" on:click={exitMobilePreview} title="Voltar ao Desktop">
        <Monitor size={16} />
      </button>
    </header>

    <main class="m-content">
      <div class="m-card vl-glass">
        <div class="m-app-head">
          <div class="m-app-logo"><Image size={22} color="#e11d48" /></div>
          <div>
            <div class="m-app-title">Immich</div>
            <span class="vl-badge vl-badge-green">Healthy</span>
          </div>
        </div>
        <div class="m-domain">fotos.dominio · Self-hosted · Fotos e vídeos</div>

        <div class="m-kv-list">
          <div class="m-kv">
            <span><GitCommit size={15} /> Commit</span>
            <strong>a3f8c2e</strong>
          </div>
          <div class="m-kv">
            <span><GitBranch size={15} /> Branch</span>
            <strong>main</strong>
          </div>
          <div class="m-kv">
            <span><Rocket size={15} /> Último deploy</span>
            <strong>Hoje, 14:32</strong>
          </div>
          <div class="m-kv">
            <span><HeartPulse size={15} /> Healthcheck</span>
            <span class="vl-badge vl-badge-green">200 OK</span>
          </div>
          <div class="m-kv">
            <span><Database size={15} /> Backup</span>
            <span class="vl-badge vl-badge-green">Sucesso</span>
          </div>
        </div>
      </div>

      <div class="m-alert vl-glass">
        <AlertTriangle size={18} color="var(--vl-red)" />
        <div class="m-alert-text">
          <strong>Drift detectado: Nextcloud difere do Git</strong>
          <span>O estado atual diverge do repositório.</span>
        </div>
        <button class="vl-btn">Comparar</button>
      </div>

      <div class="m-card vl-glass">
        <div class="m-sec-head">
          <strong>Linha do tempo</strong>
          <span>Ver histórico</span>
        </div>
        <div class="m-tl">
          <div class="m-tl-row">
            <span class="vl-dot vl-dot-green"></span>
            <div><strong>Commit enviado</strong> · a3f8c2e</div>
            <time>14:28</time>
          </div>
          <div class="m-tl-row">
            <span class="vl-dot vl-dot-green"></span>
            <div><strong>Deploy concluído</strong> · v1.118.2</div>
            <time>14:32</time>
          </div>
          <div class="m-tl-row">
            <span class="vl-dot vl-dot-green"></span>
            <div><strong>Healthcheck OK</strong> · 200 OK</div>
            <time>14:33</time>
          </div>
        </div>
      </div>

      <div class="m-git-actions">
        <button class="vl-btn"><FileDiff size={14} /> Ver diff</button>
        <button class="vl-btn"><RotateCcw size={14} /> Rollback</button>
        <button class="vl-btn vl-btn-primary"><GitPullRequest size={14} /> Atualizar via PR</button>
      </div>
    </main>
  {:else}
    <header class="m-header">
      <div class="m-brand">
        <div class="m-logo">V</div>
        <div>
          <div class="m-title">VerticeLab</div>
          <div class="m-sub">Painel da sua homelab</div>
        </div>
      </div>
      <div class="m-head-btns">
        <button class="m-icon-btn" on:click={exitMobilePreview} title="Voltar ao Desktop">
          <Monitor size={16} />
        </button>
        <button class="m-icon-btn"><Bell size={16} /></button>
        <button class="m-icon-btn"><Settings size={16} /></button>
      </div>
    </header>

    <main class="m-content">
      <div class="m-greet">
        <h1>Início</h1>
        <p>Bom dia, admin · ter, 24 de jun.</p>
      </div>

      <div class="m-card vl-glass">
        <div class="m-host-head">
          <Laptop size={18} />
          <div>
            <strong>Dell 5400</strong> <span class="vl-badge vl-badge-green">saudável</span>
            <div class="m-host-sub">Latitude 5400 · Debian 12</div>
          </div>
          <ChevronRight size={16} />
        </div>
        <div class="m-host-metrics">
          <div><span><Cpu size={13} /> CPU</span><strong>18%</strong></div>
          <div><span><MemoryStick size={13} /> RAM</span><strong>42%</strong></div>
          <div><span><Thermometer size={13} /> Temp.</span><strong>47°C</strong></div>
        </div>
      </div>

      <div class="m-alert vl-glass">
        <AlertTriangle size={18} color="var(--vl-red)" />
        <div class="m-alert-text">
          <strong>Ação necessária</strong>
          <span>Backup do Paperless está há 2 dias sem concluir.</span>
        </div>
      </div>

      <div class="m-sec-head">
        <strong>Serviços</strong>
        <span on:click={() => mobileTab.set('apps')}>Ver todos &gt;</span>
      </div>

      <div class="m-services-grid">
        {#each services as srv}
          <button class="m-srv-card vl-glass" on:click={() => mobileTab.set('apps')}>
            <div class="m-srv-icon" style="background: {srv.color}22; color: {srv.color}">
              <svelte:component this={srv.icon} size={22} />
            </div>
            <div class="m-srv-name">{srv.name}</div>
            <div class="m-srv-sub">{srv.sub}</div>
            <div class="m-srv-on"><span class="vl-dot vl-dot-green"></span> Online</div>
          </button>
        {/each}
      </div>

      <div class="m-sec-head">
        <strong>Resumo</strong>
      </div>

      <div class="m-summary-grid">
        <div class="m-card vl-glass">
          <div class="m-sum-top"><Database size={15} /> <span>Backup</span></div>
          <strong>Hoje, 03:00</strong>
          <small>1,8 TB de 2,1 TB · 85%</small>
        </div>
        <div class="m-card vl-glass">
          <div class="m-sum-top"><HardDrive size={15} /> <span>Armazenamento</span></div>
          <strong>68% usado</strong>
          <small>Livre: 704 GB de 2 TB</small>
        </div>
      </div>
    </main>
  {/if}

  <nav class="m-bottom-nav vl-glass">
    {#each tabs as tab}
      <button
        class="m-tab"
        class:active={$mobileTab === tab.id}
        on:click={() => mobileTab.set(tab.id)}
      >
        <svelte:component this={tab.icon} size={18} />
        <span>{tab.label}</span>
      </button>
    {/each}
  </nav>
</div>

<style>
  .mobile-shell {
    max-width: 430px;
    margin: 0 auto;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    padding: 12px 14px 82px;
    gap: 12px;
  }

  .m-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 4px 0;
  }

  .m-brand {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .m-logo {
    width: 32px;
    height: 32px;
    border-radius: 9px;
    background: var(--vl-accent);
    color: #fff;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .m-title {
    font-weight: 700;
    font-size: 16px;
  }

  .m-sub {
    font-size: 11px;
    color: var(--vl-text-muted);
  }

  .m-brand-center {
    text-align: center;
  }

  .m-brand-center span {
    display: block;
    font-size: 10px;
    letter-spacing: 0.08em;
    color: var(--vl-text-dim);
  }

  .m-head-btns {
    display: flex;
    gap: 8px;
  }

  .m-icon-btn {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    border: 1px solid var(--vl-border);
    background: var(--vl-surface);
    color: var(--vl-text);
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
  }

  .m-content {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .m-greet h1 {
    margin: 0;
    font-size: 24px;
  }

  .m-greet p {
    margin: 2px 0 0;
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .m-card {
    padding: 14px;
    border-radius: 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .m-host-head {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .m-host-head > div {
    flex: 1;
  }

  .m-host-sub {
    font-size: 11.5px;
    color: var(--vl-text-muted);
  }

  .m-host-metrics {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--vl-border);
  }

  .m-host-metrics span {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
    color: var(--vl-text-muted);
  }

  .m-host-metrics strong {
    font-size: 16px;
  }

  .m-alert {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 12px;
    border-radius: 14px;
    border-color: rgba(239, 68, 68, 0.35);
    background: rgba(239, 68, 68, 0.08);
  }

  .m-alert-text {
    flex: 1;
    font-size: 12px;
  }

  .m-alert-text strong {
    display: block;
    color: var(--vl-red);
  }

  .m-sec-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 14px;
  }

  .m-sec-head span {
    font-size: 12px;
    color: var(--vl-accent);
    cursor: pointer;
  }

  .m-services-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }

  .m-srv-card {
    padding: 12px 8px;
    border-radius: 14px;
    text-align: center;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
    color: var(--vl-text);
    cursor: pointer;
  }

  .m-srv-icon {
    width: 40px;
    height: 40px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    margin-bottom: 4px;
  }

  .m-srv-name {
    font-size: 12.5px;
    font-weight: 600;
  }

  .m-srv-sub {
    font-size: 10px;
    color: var(--vl-text-dim);
  }

  .m-srv-on {
    font-size: 10.5px;
    color: var(--vl-green);
    display: flex;
    align-items: center;
    gap: 4px;
  }

  .m-summary-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }

  .m-sum-top {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .m-summary-grid small {
    font-size: 11px;
    color: var(--vl-text-dim);
  }

  .m-app-head {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .m-app-logo {
    width: 44px;
    height: 44px;
    border-radius: 12px;
    background: var(--vl-accent-soft);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .m-app-title {
    font-size: 18px;
    font-weight: 700;
  }

  .m-domain {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .m-kv-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--vl-border);
  }

  .m-kv {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 13px;
  }

  .m-kv span {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    color: var(--vl-text-muted);
  }

  .m-tl {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .m-tl-row {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12.5px;
  }

  .m-tl-row time {
    margin-left: auto;
    font-size: 11px;
    color: var(--vl-text-dim);
  }

  .m-git-actions {
    display: flex;
    gap: 8px;
  }

  .m-git-actions .vl-btn {
    flex: 1;
    font-size: 12px;
    padding: 9px 8px;
  }

  .m-bottom-nav {
    position: fixed;
    bottom: 10px;
    left: 50%;
    transform: translateX(-50%);
    width: calc(100% - 24px);
    max-width: 406px;
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    padding: 6px 4px;
    border-radius: 18px;
    z-index: 50;
  }

  .m-tab {
    background: transparent;
    border: none;
    color: var(--vl-text-muted);
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 3px;
    font-size: 10.5px;
    padding: 4px;
    cursor: pointer;
  }

  .m-tab.active {
    color: var(--vl-accent);
    font-weight: 600;
  }
</style>
