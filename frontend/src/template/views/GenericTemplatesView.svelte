<script>
  import {
    Plus,
    Trash2,
    Settings,
    Search,
    Check,
    Sliders,
    Layers,
    Terminal,
    Shield,
  } from 'lucide-svelte';
  import SelfhIcon from '../components/SelfhIcon.svelte';

  const selfhApps = [
    { slug: 'immich', name: 'Immich' },
    { slug: 'nextcloud', name: 'Nextcloud' },
    { slug: 'paperless-ngx', name: 'Paperless-ngx' },
    { slug: 'jellyfin', name: 'Jellyfin' },
    { slug: 'vaultwarden', name: 'Vaultwarden' },
    { slug: 'portainer', name: 'Portainer' },
    { slug: 'traefik', name: 'Traefik' },
    { slug: 'pi-hole', name: 'Pi-hole' },
    { slug: 'grafana', name: 'Grafana' },
    { slug: 'home-assistant', name: 'Home Assistant' },
    { slug: 'sonarr', name: 'Sonarr' },
    { slug: 'radarr', name: 'Radarr' },
  ];

  const sampleRows = [
    { name: 'immich-server', stack: 'media', port: '2283', status: 'Running' },
    { name: 'nextcloud-app', stack: 'cloud', port: '8080', status: 'Running' },
    { name: 'traefik-proxy', stack: 'infra', port: '443', status: 'Healthy' },
  ];
</script>

<section class="page">
  <div class="page-head">
    <div>
      <h1>UI Kit &amp; Telas Genéricas</h1>
      <p>Padrões de grid, botões, menus, espaçamentos e ícones selfh.st/apps para novas telas (Desktop &amp; Mobile).</p>
    </div>
  </div>

  <!-- Botões e Badges -->
  <div class="panel vl-glass">
    <h3>Botões &amp; Tamanhos</h3>
    <div class="row-wrap">
      <button class="vl-btn vl-btn-primary"><Plus size={14} /> Primário</button>
      <button class="vl-btn vl-btn-secondary">Secundário</button>
      <button class="vl-btn vl-btn-ghost">Ghost</button>
      <button class="vl-btn vl-btn-danger"><Trash2 size={14} /> Perigo</button>
      <button class="vl-btn vl-btn-primary vl-btn-sm">Pequeno</button>
      <button class="vl-btn vl-btn-primary vl-btn-lg">Grande</button>
    </div>
  </div>

  <!-- Ícones selfh.st/apps (SVG via CDN) -->
  <div class="panel vl-glass">
    <div class="panel-head">
      <h3>Ícones de Containers (selfh.st/apps · SVG CDN)</h3>
      <span class="vl-badge vl-badge-green">0 bytes em disco</span>
    </div>
    <div class="vl-grid-4">
      {#each selfhApps as app}
        <div class="icon-demo">
          <SelfhIcon slug={app.slug} size={28} alt={app.name} />
          <div>
            <strong>{app.name}</strong>
            <span>{app.slug}.svg</span>
          </div>
        </div>
      {/each}
    </div>
  </div>

  <!-- Grid Padrão + Menu + Formulário -->
  <div class="vl-grid-2">
    <div class="panel vl-glass">
      <h3>Modelo de Menu Padrão</h3>
      <div class="vl-menu">
        <button class="vl-menu-item active"><Layers size={15} /> Visão Geral</button>
        <button class="vl-menu-item"><Sliders size={15} /> Parâmetros</button>
        <button class="vl-menu-item"><Terminal size={15} /> Logs do Container</button>
        <button class="vl-menu-item"><Shield size={15} /> Permissões</button>
      </div>
    </div>

    <div class="panel vl-glass">
      <h3>Tela Genérica: Formulário</h3>
      <div class="form-stack">
        <input class="vl-input" type="text" placeholder="Nome do container (ex: audiobookshelf)" />
        <select class="vl-select">
          <option>Rede: bridge (padrão)</option>
          <option>Rede: traefik-public</option>
        </select>
        <button class="vl-btn vl-btn-primary"><Check size={14} /> Guardar configuração</button>
      </div>
    </div>
  </div>

  <!-- Tela Genérica: Tabela / Lista -->
  <div class="panel vl-glass">
    <div class="panel-head">
      <h3>Tela Genérica: Lista &amp; Filtros</h3>
      <div class="search-mini">
        <Search size={14} />
        <input class="vl-input" type="text" placeholder="Filtrar..." />
      </div>
    </div>
    <div class="vl-table-wrap">
      <table class="vl-table">
        <thead>
          <tr>
            <th>Container</th>
            <th>Stack</th>
            <th>Porta</th>
            <th>Estado</th>
          </tr>
        </thead>
        <tbody>
          {#each sampleRows as row}
            <tr>
              <td><strong>{row.name}</strong></td>
              <td>{row.stack}</td>
              <td>{row.port}</td>
              <td><span class="vl-badge vl-badge-green">{row.status}</span></td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  </div>
</section>

<style>
  .page {
    display: flex;
    flex-direction: column;
    gap: 16px;
  }

  .page-head h1 {
    margin: 0;
    font-size: 22px;
  }

  .page-head p {
    margin: 4px 0 0;
    font-size: 13px;
    color: var(--vl-text-muted);
  }

  .panel {
    padding: 16px;
    border-radius: var(--vl-radius-md);
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .panel h3 {
    margin: 0;
    font-size: 15px;
  }

  .panel-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }

  .row-wrap {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
  }

  .icon-demo {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px;
    border-radius: var(--vl-radius-sm);
    background: rgba(0, 0, 0, 0.14);
    border: 1px solid var(--vl-border);
  }

  .icon-demo strong {
    display: block;
    font-size: 13px;
  }

  .icon-demo span {
    font-size: 11px;
    color: var(--vl-text-dim);
  }

  .form-stack {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  .search-mini {
    display: flex;
    align-items: center;
    gap: 6px;
    width: 200px;
  }
</style>
