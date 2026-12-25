<script>
  import {
    Home,
    LayoutGrid,
    GitBranch,
    Activity,
    HardDrive,
    Palette,
    Server,
    ExternalLink,
    ChevronRight,
    Layers,
    LogIn,
  } from 'lucide-svelte';
  import { activeRoute } from '../store.js';

  const navItems = [
    { id: 'inicio', label: 'Início', icon: Home },
    { id: 'gitops', label: 'Apps & GitOps', icon: GitBranch, badge: '12' },
    { id: 'operacao', label: 'Operação', icon: Activity },
    { id: 'aparencia', label: 'Aparência', icon: Palette },
    { id: 'uikit', label: 'UI Kit & Genéricas', icon: Layers },
    { id: 'login', label: 'Tela de Login', icon: LogIn },
  ];
</script>

<aside class="sidebar vl-glass">
  <div class="brand">
    <div class="brand-logo">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
        <path
          d="M4 5L12 19L20 5H15.5L12 11.5L8.5 5H4Z"
          fill="var(--vl-accent)"
        />
      </svg>
    </div>
    <div>
      <div class="brand-title">VerticeLab</div>
      <div class="brand-sub">HOMELAB · SELF-HOSTED</div>
    </div>
  </div>

  <nav class="nav-list">
    {#each navItems as item}
      <button
        class="nav-item"
        class:active={$activeRoute === item.id}
        on:click={() => activeRoute.set(item.id)}
      >
        <svelte:component this={item.icon} size={17} />
        <span class="nav-label">{item.label}</span>
        {#if item.badge}
          <span class="nav-badge">{item.badge}</span>
        {/if}
      </button>
    {/each}
  </nav>

  <div class="sidebar-footer">
    <div class="host-card">
      <div class="host-row">
        <Server size={15} />
        <span class="host-name">Dell Latitude 5400</span>
      </div>
      <div class="host-meta">Ubuntu 24.04 LTS</div>
      <div class="host-status">
        <span class="vl-dot vl-dot-green"></span>
        <span>Todos os serviços ativos</span>
      </div>
      <div class="host-bar">
        <div class="host-bar-fill"></div>
      </div>
    </div>

    <div class="version-row">
      <span>VerticeLab v1.4.2</span>
      <ExternalLink size={13} />
    </div>

    <div class="user-card">
      <div class="avatar">VL</div>
      <div class="user-info">
        <div class="user-name">admin</div>
        <div class="user-role">Administrador</div>
      </div>
      <ChevronRight size={15} />
    </div>
  </div>
</aside>

<style>
  .sidebar {
    width: 240px;
    flex-shrink: 0;
    display: flex;
    flex-direction: column;
    padding: 16px 12px;
    border-radius: 16px;
    height: calc(100vh - 24px);
    position: sticky;
    top: 12px;
  }

  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 4px 8px 18px;
  }

  .brand-logo {
    width: 34px;
    height: 34px;
    border-radius: 10px;
    background: var(--vl-accent-soft);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .brand-title {
    font-weight: 700;
    font-size: 16px;
    letter-spacing: -0.02em;
  }

  .brand-sub {
    font-size: 10px;
    color: var(--vl-text-dim);
    letter-spacing: 0.06em;
  }

  .nav-list {
    display: flex;
    flex-direction: column;
    gap: 4px;
    flex: 1;
  }

  .nav-item {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 9px 12px;
    border-radius: 10px;
    border: none;
    background: transparent;
    color: var(--vl-text-muted);
    font-size: 13.5px;
    font-weight: 500;
    cursor: pointer;
    text-align: left;
    transition: all 0.15s ease;
  }

  .nav-item:hover {
    background: var(--vl-surface-hover);
    color: var(--vl-text);
  }

  .nav-item.active {
    background: var(--vl-accent-soft);
    color: var(--vl-accent);
    font-weight: 600;
  }

  .nav-label {
    flex: 1;
  }

  .nav-badge {
    font-size: 11px;
    padding: 1px 7px;
    border-radius: 999px;
    background: var(--vl-border);
    color: var(--vl-text);
  }

  .sidebar-footer {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding-top: 12px;
    border-top: 1px solid var(--vl-border);
  }

  .host-card {
    padding: 10px;
    border-radius: 10px;
    background: rgba(0, 0, 0, 0.14);
    border: 1px solid var(--vl-border);
  }

  .host-row {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 12.5px;
    font-weight: 600;
  }

  .host-meta {
    font-size: 11px;
    color: var(--vl-text-dim);
    margin: 2px 0 6px;
  }

  .host-status {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    color: var(--vl-green);
    margin-bottom: 6px;
  }

  .host-bar {
    height: 3px;
    border-radius: 99px;
    background: var(--vl-border);
    overflow: hidden;
  }

  .host-bar-fill {
    width: 68%;
    height: 100%;
    background: var(--vl-accent);
  }

  .version-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11px;
    color: var(--vl-text-dim);
    padding: 0 4px;
  }

  .user-card {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 6px 8px;
    border-radius: 10px;
    background: var(--vl-surface-hover);
  }

  .avatar {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    background: var(--vl-accent);
    color: #fff;
    font-size: 12px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .user-info {
    flex: 1;
  }

  .user-name {
    font-size: 12.5px;
    font-weight: 600;
  }

  .user-role {
    font-size: 11px;
    color: var(--vl-text-dim);
  }
</style>
