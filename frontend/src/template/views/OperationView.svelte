<script>
  import {
    AlertTriangle,
    Server,
    Thermometer,
    Fan,
    ShieldCheck,
    Plus,
    Activity,
    Box,
  } from 'lucide-svelte';

  const hosts = [
    {
      name: 'Dell 5400',
      model: 'Dell Latitude 5400 · Proxmox VE',
      ip: '192.168.1.21',
      uptime: '42d 07:14',
      cpu: 23,
      ram: 58,
      disk: 41,
      temp: '48 °C',
      fan: '1.240 rpm',
      vms: 'VMs 5 · CTs 3 · vCPU 8',
    },
    {
      name: 'IdeaPad Caronte',
      model: 'Lenovo IdeaPad 3 · Ubuntu 24.04 LTS',
      ip: '192.168.1.32',
      uptime: '18d 03:47',
      cpu: 31,
      ram: 47,
      disk: 78,
      temp: '56 °C',
      fan: '2.010 rpm',
      vms: 'VMs 0 · CTs 7 · vCPU 12',
    },
  ];

  const deploys = [
    { app: 'paperless-ngx', ver: 'v2.14.0 → v2.15.1', host: 'Dell 5400 · Docker Compose', status: 'Sucesso', ok: true },
    { app: 'vaultwarden', ver: '1.31.1 → 1.31.3', host: 'IdeaPad Caronte · Portainer', status: 'Sucesso', ok: true },
    { app: 'uptime-kuma', ver: '1.23.13 → 1.23.16', host: 'Dell 5400 · Watchtower', status: 'Sucesso', ok: true },
    { app: 'jellyfin', ver: '10.9.1 → 10.9.3', host: 'Atlas · Docker', status: 'Falhou', ok: false },
  ];
</script>

<section class="page">
  <div class="alert-bar vl-glass">
    <div class="alert-left">
      <AlertTriangle size={18} color="var(--vl-red)" />
      <div>
        <strong>2 alertas ativos exigem ação</strong>
        <span>Exibindo apenas itens que precisam de atenção.</span>
      </div>
    </div>
    <div class="alert-chips">
      <span class="vl-badge vl-badge-red">Backup do Paperless falhou</span>
      <span class="vl-badge vl-badge-amber">Disco Atlas 78%</span>
    </div>
  </div>

  <div class="page-head">
    <div>
      <h1>Visão Geral</h1>
      <p>Visão operacional dos seus 3 hosts · Atualizado há 12s</p>
    </div>
    <div class="head-actions">
      <button class="vl-btn">24h</button>
      <button class="vl-btn">7d</button>
      <button class="vl-btn vl-btn-primary"><Plus size={14} /> Adicionar host</button>
    </div>
  </div>

  <div class="hosts-grid">
    {#each hosts as host}
      <div class="host-panel vl-glass">
        <div class="host-top">
          <div class="host-id">
            <Server size={20} />
            <div>
              <div class="host-title">{host.name}</div>
              <div class="host-sub">{host.model}</div>
            </div>
          </div>
          <span class="vl-badge vl-badge-green">Operacional</span>
        </div>

        <div class="host-ip">{host.ip} · Uptime {host.uptime}</div>

        <div class="metrics-row">
          <div class="metric-box">
            <span>CPU</span>
            <strong>{host.cpu}%</strong>
            <div class="bar"><div class="fill" style="width: {host.cpu}%"></div></div>
          </div>
          <div class="metric-box">
            <span>RAM</span>
            <strong>{host.ram}%</strong>
            <div class="bar"><div class="fill" style="width: {host.ram}%"></div></div>
          </div>
          <div class="metric-box">
            <span>Disco</span>
            <strong class:warn={host.disk > 75}>{host.disk}%</strong>
            <div class="bar"><div class="fill" class:warn={host.disk > 75} style="width: {host.disk}%"></div></div>
          </div>
        </div>

        <div class="hw-row">
          <span><Thermometer size={14} /> {host.temp}</span>
          <span><Fan size={14} /> {host.fan}</span>
          <span><ShieldCheck size={14} color="var(--vl-green)" /> SMART OK</span>
        </div>

        <div class="host-foot">{host.vms}</div>
      </div>
    {/each}
  </div>

  <div class="ops-bottom">
    <div class="panel vl-glass">
      <div class="panel-head">
        <h3><Activity size={16} /> Atividade da rede</h3>
        <span>Download 184 Mb/s · Upload 62 Mb/s</span>
      </div>
      <div class="chart-placeholder">
        <svg viewBox="0 0 400 100" preserveAspectRatio="none">
          <path
            d="M0,70 Q50,40 100,55 T200,35 T300,50 T400,25 L400,100 L0,100 Z"
            fill="var(--vl-green-soft)"
          />
          <path
            d="M0,70 Q50,40 100,55 T200,35 T300,50 T400,25"
            fill="none"
            stroke="var(--vl-green)"
            stroke-width="2.5"
          />
        </svg>
      </div>
    </div>

    <div class="panel vl-glass">
      <div class="panel-head">
        <h3><Box size={16} /> Implantações recentes</h3>
        <span>Ver histórico</span>
      </div>
      <div class="deploy-list">
        {#each deploys as d}
          <div class="deploy-item">
            <div>
              <strong>{d.app}</strong> <span class="ver">{d.ver}</span>
              <div class="d-host">{d.host}</div>
            </div>
            <span class="vl-badge" class:vl-badge-green={d.ok} class:vl-badge-red={!d.ok}>
              {d.status}
            </span>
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

  .alert-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 12px 16px;
    border-radius: 12px;
    border-color: rgba(239, 68, 68, 0.35);
    background: rgba(239, 68, 68, 0.08);
    gap: 12px;
    flex-wrap: wrap;
  }

  .alert-left {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 13px;
  }

  .alert-left span {
    display: block;
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .alert-chips {
    display: flex;
    gap: 8px;
  }

  .page-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .page-head h1 {
    margin: 0;
    font-size: 22px;
  }

  .page-head p {
    margin: 3px 0 0;
    font-size: 12.5px;
    color: var(--vl-text-muted);
  }

  .head-actions {
    display: flex;
    gap: 8px;
  }

  .hosts-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
  }

  .host-panel {
    padding: 16px;
    border-radius: 14px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .host-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .host-id {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  .host-title {
    font-size: 15px;
    font-weight: 700;
  }

  .host-sub {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .host-ip {
    font-size: 12px;
    color: var(--vl-text-dim);
  }

  .metrics-row {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
  }

  .metric-box span {
    font-size: 11.5px;
    color: var(--vl-text-muted);
  }

  .metric-box strong {
    display: block;
    font-size: 20px;
    margin: 2px 0 6px;
  }

  .metric-box strong.warn {
    color: var(--vl-red);
  }

  .bar {
    height: 4px;
    border-radius: 99px;
    background: var(--vl-border);
    overflow: hidden;
  }

  .fill {
    height: 100%;
    background: var(--vl-accent);
  }

  .fill.warn {
    background: var(--vl-red);
  }

  .hw-row {
    display: flex;
    gap: 16px;
    font-size: 12px;
    color: var(--vl-text-muted);
    padding-top: 8px;
    border-top: 1px solid var(--vl-border);
  }

  .hw-row span {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }

  .host-foot {
    font-size: 12px;
    color: var(--vl-text-dim);
  }

  .ops-bottom {
    display: grid;
    grid-template-columns: 1.2fr 1fr;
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
    margin-bottom: 12px;
  }

  .panel-head h3 {
    margin: 0;
    font-size: 15px;
    display: inline-flex;
    align-items: center;
    gap: 7px;
  }

  .panel-head span {
    font-size: 12px;
    color: var(--vl-text-muted);
  }

  .chart-placeholder {
    height: 150px;
    border-radius: 10px;
    background: rgba(0, 0, 0, 0.14);
    overflow: hidden;
  }

  .chart-placeholder svg {
    width: 100%;
    height: 100%;
  }

  .deploy-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .deploy-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 13px;
  }

  .ver {
    font-size: 11.5px;
    color: var(--vl-text-muted);
  }

  .d-host {
    font-size: 11.5px;
    color: var(--vl-text-dim);
  }

  @media (max-width: 1100px) {
    .hosts-grid,
    .ops-bottom {
      grid-template-columns: 1fr;
    }
  }
</style>
