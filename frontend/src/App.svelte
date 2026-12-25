<script>
  import { onMount } from 'svelte';
  import AppCard from './components/AppCard.svelte';
  import HealthBadge from './components/HealthBadge.svelte';
  import WallpaperPicker from './components/WallpaperPicker.svelte';
  import AppGitops from './components/AppGitops.svelte';
  import Arquivos from './components/Arquivos.svelte';
  import { api, apiPost } from './lib/api.js';
  import { readCache, writeCache } from './lib/cache.js';
  import { applyTheme, validateTheme } from './lib/theme.js';
  import officialThemes from './lib/official-themes.json';

  let route = location.hash.replace('#','') || '/';
  let loading = true, error = '', needLogin = false, user = null;
  // Último snapshot salvo neste dispositivo: a tela abre com ele e depois atualiza.
  let containers = readCache('vl-cache-containers', []), routes = [], system = null, stacks = [], smart = null, history = [], health = null;
  let komodoState = 'idle', komodoMsg = '';
  let search = '';
  let catalogData = readCache('vl-cache-catalog', { apps: [], total: 0, total_pages: 1, page: 1, counts: {} });
  let catalogQ = '', catalogCat = '', catalogPage = 1, catalogLoaded = false, catalogLoading = false, catalogErr = '';
  let selectedApp = null, selectedDetail = null, detailLoading = false;
  let username = '', password = '', loginError = '';
  let themes = [...officialThemes];
  let themeId = localStorage.getItem('vl-theme') || 'casa-escuro';
  let wallpaper = localStorage.getItem('vl-wallpaper') || '';
  let blur = Number(localStorage.getItem('vl-blur') || 0);
  let overlay = Number(localStorage.getItem('vl-overlay') || 0.35);
  let opacity = Number(localStorage.getItem('vl-opacity') || 0.88);
  let themeMsg = '';

  $: currentTheme = themes.find(t => t.id === themeId) || themes[0];
  $: if (currentTheme) { applyTheme(currentTheme); localStorage.setItem('vl-theme', themeId); }
  // Migração: quem abriu a primeira versão ficou com papel de parede vazio e
  // opacidade genérica salvos, escondendo o tema. Na primeira abertura desta
  // versão, a aparência volta a ser a do tema escolhido.
  // v3: aplica uma vez o papel de parede do tema escolhido (os temas escuros agora são lisos, como o mock 01).
  if (!localStorage.getItem('vl-appearance-v3')) {
    const t3 = themes.find(x => x.id === themeId) || themes[0];
    if (t3) wallpaper = t3.wallpaper && t3.wallpaper !== 'nenhum' ? '/wallpapers/' + t3.wallpaper : '';
    localStorage.setItem('vl-appearance-v3', '1');
  }
  if (!localStorage.getItem('vl-appearance-v2')) {
    const t = themes.find(x => x.id === themeId) || themes[0];
    if (t) {
      wallpaper = t.wallpaper && t.wallpaper !== 'nenhum' ? '/wallpapers/' + t.wallpaper : '';
      overlay = Number(t.tokens['--vl-wallpaper-overlay'] ?? 0.35);
      opacity = Number(t.tokens['--vl-panel-opacity'] ?? 0.88);
      blur = 0;
    }
    localStorage.setItem('vl-appearance-v2', '1');
  }
  $: { localStorage.setItem('vl-wallpaper', wallpaper); localStorage.setItem('vl-blur', blur); localStorage.setItem('vl-overlay', overlay); localStorage.setItem('vl-opacity', opacity);
       document.documentElement.style.setProperty('--wp-blur', blur + 'px');
       document.documentElement.style.setProperty('--wp-overlay', overlay);
       document.documentElement.style.setProperty('--vl-panel-opacity', opacity); }

  function selectTheme(t) {
    themeId = t.id;
    wallpaper = t.wallpaper && t.wallpaper !== 'nenhum' ? '/wallpapers/' + t.wallpaper : '';
    overlay = Number(t.tokens['--vl-wallpaper-overlay'] ?? overlay);
    opacity = Number(t.tokens['--vl-panel-opacity'] ?? opacity);
    blur = 0;
    themeMsg = `Tema ${t.name} aplicado.`;
  }

  $: filtered = containers.filter(c => c.name.toLowerCase().includes(search.toLowerCase()));
  $: running = containers.filter(c => c.status === 'running').length;

  // Alertas agrupados: um grupo por estado/tipo, nunca um banner por container.
  $: alertGroups = (() => {
    const groups = [];
    const byStatus = {};
    for (const c of containers.filter(c => c.status !== 'running')) (byStatus[c.status] ||= []).push(c.name);
    const labels = { exited:'parado', created:'criado e não iniciado', paused:'pausado', restarting:'reiniciando', dead:'com falha' };
    for (const [status, names] of Object.entries(byStatus)) {
      groups.push({
        title: names.length === 1 ? `1 app ${labels[status] || status}` : `${names.length} apps ${labels[status] || status}s`,
        action: 'Verifique se devem estar rodando ou inicie pelo painel em /legado.',
        items: names
      });
    }
    const badRoutes = routes.filter(r => !r.ok);
    if (badRoutes.length) groups.push({
      title: badRoutes.length === 1 ? '1 rota não respondeu' : `${badRoutes.length} rotas não responderam`,
      action: 'Confira o container e o Traefik.',
      items: badRoutes.map(r => r.host)
    });
    for (const d of (system?.disks || []).filter(d => d.percent >= 85)) groups.push({
      title: `Disco ${d.mount} em ${d.percent}%`,
      action: 'Libere espaço ou amplie o armazenamento.',
      items: [`${d.used_gb}/${d.total_gb} GB em ${d.mount}`]
    });
    if (system?.temp_c >= 80) groups.push({
      title: `Temperatura alta: ${system.temp_c}°C`,
      action: 'Confira ventilação e carga da máquina.',
      items: [`Sensor retornado pela API: ${system.temp_c}°C`]
    });
    return groups;
  })();
  $: alertSummary = alertGroups.map(g => g.title.toLowerCase()).join(' · ');

  $: detailName = route.startsWith('/app/') ? decodeURIComponent(route.slice(5)) : '';
  $: detail = containers.find(c => c.name === detailName);
  $: detailRoute = routes.find(r => detailName.includes(r.name) || r.name.includes(detailName));
  $: memPercent = system?.mem_total_gb ? Math.round(100 * system.mem_used_gb / system.mem_total_gb) : null;
  $: mainDisk = system?.disks?.[0] || null;

  function nav(){ route = location.hash.replace('#','') || '/'; }
  async function load(){
    // Com cache, a tela já aparece com os dados salvos; sem cache, mostra "Carregando".
    loading = containers.length === 0; error = '';
    try {
      user = await api('/api/auth/me'); needLogin = false;
      // Komodo NÃO entra na carga inicial: só é consultado na tela Mais,
      // para a tela Casa não gerar 503 no console quando ele está fora.
      // Cada resposta entra na tela assim que chega: /api/containers sem cache pode levar ~27 s
      // e não pode segurar métricas, rotas e catálogo.
      await Promise.allSettled([
        api('/api/health').then(v => { health = v; }),
        api('/api/containers').then(v => { containers = v.containers || []; writeCache('vl-cache-containers', containers); }),
        api('/api/routes').then(v => { routes = v.routes || []; }),
        api('/api/system').then(v => { system = v; }),
        api('/api/catalog?per_page=24').then(v => { catalogData = v; writeCache('vl-cache-catalog', catalogData); }),
        api('/api/disks/smart').then(v => { smart = v; }),
        api('/api/history').then(v => { history = v.history || []; })]);
    } catch(e) {
      if (e.status === 401) needLogin = true; else error = 'Não foi possível falar com a API do VerticeLab. O painel anterior continua em /legado.';
    } finally { loading = false; }
  }
  async function loadKomodo(){
    if (komodoState === 'loading' || komodoState === 'done') return;
    komodoState = 'loading';
    try {
      const d = await api('/api/komodo/stacks');
      stacks = d.stacks || [];
      komodoMsg = d.available === false ? (d.message || 'Komodo não configurado ou inacessível agora.') : '';
      komodoState = 'done';
    } catch(e) {
      stacks = [];
      komodoMsg = 'Komodo indisponível agora. O restante do painel segue funcionando.';
      komodoState = 'done';
    }
  }
  $: if (route === '/mais' && user) loadKomodo();
  // Rede só de leitura (/api/network e /api/settings/network); nenhuma mudança é feita aqui.
  let network = null, networkErr = '';
  async function loadNetwork(){
    try { network = await api('/api/network'); networkErr = ''; }
    catch(e) { networkErr = 'Rede indisponível agora.'; }
  }
  $: if (route === '/mais' && user && !network && !networkErr) loadNetwork();
  async function login(){
    loginError='';
    try { user = await apiPost('/api/auth/login', {username, password}); password=''; await load(); }
    catch(e){ loginError='Usuário ou senha inválidos, ou muitas tentativas. Aguarde e tente de novo.'; }
  }
  // Loja: mesma API e mesmos parâmetros do painel anterior (busca, categoria, página).
  async function loadCatalog(page = 1){
    catalogLoading = true; catalogErr = ''; catalogPage = page;
    try {
      const qs = new URLSearchParams({ q: catalogQ, category: catalogCat, page: String(page), per_page: '24' });
      catalogData = await api('/api/catalog?' + qs.toString());
      if (!catalogQ && !catalogCat && page === 1) writeCache('vl-cache-catalog', catalogData);
    } catch(e) {
      catalogErr = 'Catálogo indisponível agora. Mostrando o último resultado salvo, se houver.';
    } finally { catalogLoading = false; }
  }
  $: if (route === '/loja' && user && !catalogLoaded) { catalogLoaded = true; loadCatalog(1); }
  let installSub = '', installPort = null, installAuth = 'auth', installRate = false, installBusy = false, installMsg = '', installOk = true;
  function prepareInstall(app){ installSub = app.id; installPort = app.port ?? null; installAuth = 'auth'; installRate = false; installMsg = ''; }
  // Instalação real: POST /api/publish (gera compose, faz commit/push no Git e cria a rota).
  // Só roda com clique do usuário e confirmação explícita, porque cria uma rota pública.
  async function installApp(){
    if (!selectedApp?.image) { installOk = false; installMsg = 'Este app não tem imagem no catálogo. Instale pelo painel anterior.'; return; }
    if (!installPort) { installOk = false; installMsg = 'Informe a porta interna do app.'; return; }
    const host = `${installSub || selectedApp.id}.${health?.domain || 'seu domínio'}`;
    if (!confirm(`Publicar ${selectedApp.id} em ${host}? Isso cria uma rota pública no Traefik e um commit no repositório GitOps.`)) return;
    installBusy = true; installMsg = '';
    try {
      const r = await fetch('/api/publish', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ app_id: selectedApp.id, image: selectedApp.image, port: Number(installPort), subdomain: installSub || selectedApp.id, auth_mode: installAuth, rate_limit: installRate, with_postgres: false }) });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.detail || `Publicação recusada (HTTP ${r.status}).`);
      installOk = true; installMsg = body.message || `${selectedApp.id} publicado em ${host}.`;
      load();
    } catch (e) { installOk = false; installMsg = e.message; }
    finally { installBusy = false; }
  }
  async function openDetail(app){
    selectedApp = app; selectedDetail = null; detailLoading = true; prepareInstall(app);
    try { selectedDetail = await api(`/api/catalog/${encodeURIComponent(app.id)}`); }
    catch(e) { selectedDetail = {}; }
    finally { detailLoading = false; }
  }
  // Voltar mantém busca, categoria e página, porque a lista não é recarregada.
  function closeDetail(){ selectedApp = null; selectedDetail = null; }
  function importTheme(e){
    const f=e.target.files[0]; if(!f) return;
    f.text().then(t=>{ try{ const m=JSON.parse(t); const v=validateTheme(m);
      if(!v.ok){ themeMsg='Tema recusado: '+v.errors.join('; '); return; }
      themes=[...themes.filter(x=>x.id!==m.id), m]; selectTheme(m); }
      catch{ themeMsg='Tema recusado: arquivo não é um theme.json válido.'; } });
  }
  function exportTheme(){
    const blob=new Blob([JSON.stringify(currentTheme,null,2)],{type:'application/json'});
    const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download='theme.json'; a.click(); URL.revokeObjectURL(a.href);
  }
  onMount(()=>{ window.addEventListener('hashchange',nav); load(); return ()=>window.removeEventListener('hashchange',nav); });
  const links=[['/','Início','⌂'],['/apps','Apps','▦'],['/loja','Loja','◈'],['/alertas','Alertas','▲'],['/mais','Mais','☰']];
</script>

{#if wallpaper}<div class="wallpaper" style={`background-image:url(${wallpaper})`}></div><div class="wallpaper-shade"></div>{/if}
<div class="shell">
  <aside class="side">
    <div class="brand"><span class="mark"></span><span>VerticeLab<small>HOMELAB · SELF-HOSTED</small></span></div>
    <nav class="side-nav" aria-label="Principal">
      {#each links as [href,label,ico]}
        <a class:active={route===href} href={'#'+href}><span class="ico" aria-hidden="true">{ico}</span>{label}{#if href==='/alertas' && alertGroups.length}<span class="count" title="Grupos de alertas acionáveis">{alertGroups.length}</span>{/if}</a>
      {/each}
      <a class:active={route==='/arquivos'} href="#/arquivos"><span class="ico" aria-hidden="true">▤</span>Arquivos</a>
    </nav>
    <div class="side-foot">
      <div class="host-card">
        <strong>{health?.domain || 'VerticeLab'}</strong>
        <span class="muted">{containers.length ? `${running} de ${containers.length} apps rodando` : 'Sem dados ainda'}</span>
      </div>
      {#if user}<div class="user-card"><span class="avatar">{user.username.charAt(0).toUpperCase()}</span><span>{user.username}<br/><span class="muted">administrador</span></span></div>{/if}
    </div>
  </aside>

  <main>
    {#if needLogin}
      <section class="panel" style="max-width:440px;margin:8vh auto">
        <h1>Entrar no VerticeLab</h1>
        <form on:submit|preventDefault={login}>
          <label>Usuário <input class="search" bind:value={username} autocomplete="username" required/></label>
          <label>Senha <input class="search" type="password" bind:value={password} autocomplete="current-password" required/></label>
          {#if loginError}<p role="alert">{loginError}</p>{/if}
          <button class="btn" type="submit">Entrar</button>
        </form>
      </section>
    {:else if loading}
      <p aria-live="polite">Carregando sua casa digital…</p>
    {:else}
      <div class="m-brand">
        <div class="brand-name">VerticeLab<small>HOMELAB · SELF-HOSTED</small></div>
        <div style="display:flex;gap:.5rem">
          <a href="#/alertas" aria-label={`Alertas${alertGroups.length ? `: ${alertGroups.length} grupos` : ''}`}>▲{#if alertGroups.length}<span class="count">{alertGroups.length}</span>{/if}</a>
          <a href="#/mais" aria-label="Configurações">☰</a>
        </div>
      </div>
      <div class="topbar" class:home-hide={route==='/'}>
        <input class="search" placeholder="Buscar aplicativo…" bind:value={search} aria-label="Buscar aplicativo"/>
        <span class="status-pill"><span class="dot" class:warn={alertGroups.length > 0}></span>{alertGroups.length ? `${alertGroups.length} grupo${alertGroups.length > 1 ? 's' : ''} de atenção` : 'Tudo rodando'}</span>
        <button class="btn secondary" on:click={load}>Atualizar</button>
        <a class="btn" href="#/loja">+ Instalar app</a>
      </div>
      {#if error}<div class="alert" role="alert">{error}</div>{/if}

      {#if route === '/' || route === '/apps'}
        <section class="hero">
          <h1>{route==='/' ? 'Início' : 'Aplicativos'}</h1>
          <p>{user ? `Olá, ${user.username}. ` : ''}{containers.length ? `${running} de ${containers.length} apps rodando.` : 'Sem containers retornados pela API.'} Git e detalhes técnicos ficam dentro de cada app.</p>
        </section>

        {#if route==='/' && alertGroups.length}
          <section class="alert-summary" aria-label="Resumo de alertas">
            <strong>▲ Atenção</strong>
            <span class="muted">{alertSummary}</span>
            <a class="btn secondary" href="#/alertas">Ver alertas</a>
          </section>
        {/if}

        {#if route==='/'}
          <section class="metrics" aria-label="Saúde do sistema">
            <article class="metric">
              <div class="label"><span class="m-ico" aria-hidden="true">▣</span>CPU</div>
              <div class="value">{system?.cpu_percent_est ?? '—'}<small>%</small></div>
              <div class="sub">{system ? 'uso estimado agora' : 'sem dados ainda'}</div>
              {#if system?.cpu_percent_est != null}<div class="bar"><i style={`width:${Math.min(100, system.cpu_percent_est)}%`}></i></div>{/if}
            </article>
            <article class="metric">
              <div class="label"><span class="m-ico" aria-hidden="true">▦</span>Memória</div>
              <div class="value">{system ? system.mem_used_gb : '—'}<small>{system ? ` / ${system.mem_total_gb} GB` : ''}</small></div>
              <div class="sub">{memPercent != null ? `${memPercent}% em uso` : 'sem dados ainda'}</div>
              {#if memPercent != null}<div class="bar"><i style={`width:${memPercent}%`}></i></div>{/if}
            </article>
            <article class="metric" class:attention={system?.temp_c >= 80}>
              <div class="label"><span class="m-ico" aria-hidden="true">◐</span>Temperatura</div>
              <div class="value">{system?.temp_c ?? '—'}<small>°C</small></div>
              <div class="sub">{#if system?.temp_c >= 80}<span class="attention-text">▲ Atenção: temperatura alta</span>{:else if system?.temp_c}dentro do esperado{:else}sem sensor retornado{/if}</div>
            </article>
            <article class="metric" class:attention={mainDisk?.percent >= 85}>
              <div class="label"><span class="m-ico" aria-hidden="true">▤</span>Armazenamento</div>
              <div class="value">{mainDisk ? mainDisk.percent : '—'}<small>% usado</small></div>
              <div class="sub">{mainDisk ? `${mainDisk.used_gb}/${mainDisk.total_gb} GB · ${mainDisk.mount}` : 'sem dados ainda'}</div>
              {#if mainDisk}<div class="bar"><i class:hot={mainDisk.percent >= 85} style={`width:${Math.min(100, mainDisk.percent)}%`}></i></div>{/if}
            </article>
          </section>
        {/if}

        <div class="section-head">
          <h2>Aplicações</h2>
          <span class="muted">{filtered.length} de {containers.length}</span>
          {#if route==='/'}<a href="#/apps">Ver todas →</a>{/if}
        </div>
        {#if filtered.length}
          <section class="grid" class:tiles={route==='/'}>
            {#each filtered as app}<AppCard {app}/>{/each}
            <a class="install-card" href="#/loja">
              <span class="plus" aria-hidden="true">+</span>
              <strong>Instalar app</strong>
              <span class="muted">Procurar na Loja ou adicionar Docker</span>
              <span>Explorar loja →</span>
            </a>
          </section>
        {:else}
          <section class="panel"><h2>Nenhum aplicativo encontrado</h2><p class="muted">Sem containers retornados pela API, ou a busca não encontrou nada.</p></section>
        {/if}

        {#if route==='/'}
          <section class="cards3">
            <article class="panel">
              <h3>Backup</h3>
              <p class="big">Não configurado</p>
              <p class="muted">Ainda não há API de backup/Kopia nesta interface. Nenhum estado de backup é inventado aqui.</p>
            </article>
            <article class="panel">
              <h3>Armazenamento</h3>
              {#if mainDisk}
                <div class="storage-row">
                  <div class="donut" style={`background:conic-gradient(${mainDisk.percent >= 85 ? 'var(--vl-warning)' : 'var(--vl-accent)'} ${Math.min(100, mainDisk.percent) * 3.6}deg, var(--vl-surface-muted) 0)`} aria-label={`${mainDisk.percent}% usado em ${mainDisk.mount}`}>
                    <span class="donut-label">{mainDisk.percent}%<small>usado</small></span>
                  </div>
                  <p class="muted" style="margin:0">{mainDisk.used_gb}/{mainDisk.total_gb} GB em {mainDisk.mount}</p>
                </div>
              {/if}
              {#if system?.disks?.length}
                {#each system.disks as d}
                  <p><strong>{d.used_gb}/{d.total_gb} GB</strong> <span class="muted">{d.mount} · {d.percent}%</span></p>
                  <div class="bar"><i class:hot={d.percent >= 85} style={`width:${Math.min(100, d.percent)}%`}></i></div>
                {/each}
              {:else}<p class="muted">Sem dados ainda.</p>{/if}
            </article>
            <article class="panel">
              <h3>Atividade recente</h3>
              {#if history.length}
                <ul style="margin:0;padding-left:1.1rem">
                  {#each history.slice(0,4) as h}<li><code>{h.hash}</code> {h.message} <span class="muted">{h.date}</span></li>{/each}
                </ul>
              {:else}<p class="muted">Sem histórico retornado pela API.</p>{/if}
            </article>
          </section>
        {/if}

      {:else if route === '/loja'}
        <section class="hero"><h1>Loja</h1><p>Catálogo real da API, com busca, categorias e detalhes. Instalar publica o app pelo Git (commit e rota); se o Git não estiver configurado no servidor, a publicação mostra o erro.</p></section>
        {#if selectedApp}
          <p><button class="btn secondary" on:click={closeDetail}>← Voltar à loja</button></p>
          <section class="panel store-detail">
            <div class="store-head">
              {#if selectedApp.icon}<img src={selectedApp.icon} alt="" width="56" height="56" onerror="this.style.display='none'"/>{/if}
              <div>
                <h2>{selectedApp.name}</h2>
                <p class="muted">{selectedApp.category || 'Aplicativo'} · {selectedApp.id}{selectedApp.installed ? ' · ✅ instalado' : ''}</p>
              </div>
            </div>
            {#if detailLoading}<p class="muted" aria-live="polite">Carregando detalhes…</p>
            {:else}
              <p>{selectedDetail?.description || 'Sem descrição disponível. O índice selfh.st traz só nome, referência, formatos de ícone e tags.'}</p>
              <dl class="facts">
                <div><dt>Imagem Docker</dt><dd>{selectedApp.image || '—'}</dd></div>
                <div><dt>Porta padrão</dt><dd>{selectedApp.port ?? '—'}</dd></div>
                <div><dt>Referência</dt><dd>{selectedApp.id}</dd></div>
              </dl>
              {#if selectedDetail?.screenshots?.length}
                <div class="shots">{#each selectedDetail.screenshots as s}<img src={s} alt="" loading="lazy"/>{/each}</div>
              {:else}<p class="muted">Sem prints: o índice não traz prints.</p>{/if}
            {/if}
            {#if !selectedApp.installed}
              <form class="install-form" on:submit|preventDefault={installApp} aria-label="Instalar app">
                <label>Subdomínio <input class="search" bind:value={installSub} placeholder={selectedApp.id} required/></label>
                <label>Porta interna <input class="search" type="number" min="1" max="65535" bind:value={installPort} required/></label>
                <label>Acesso
                  <select class="search" bind:value={installAuth}>
                    <option value="auth">Com login (Authelia)</option>
                    <option value="none">Público, sem login</option>
                  </select>
                </label>
                <label class="check"><input type="checkbox" bind:checked={installRate}/> Limite de requisições</label>
                <p class="muted small">Rota: <code>{installSub || selectedApp.id}.{health?.domain || 'seu domínio'}</code></p>
                <button class="btn" type="submit" disabled={installBusy}>{installBusy ? 'Publicando…' : 'Publicar app'}</button>
                {#if installMsg}<p role="status" class:alert={!installOk}>{installMsg}</p>{/if}
              </form>
            {/if}
            <p>
              <a class="btn secondary" href="/legado">{selectedApp.installed ? 'Atualizar no painel anterior' : 'Painel anterior'}</a>
            </p>
          </section>
        {:else}
          <div class="store-bar">
            <input class="search" placeholder="Buscar na loja…" bind:value={catalogQ} on:input={() => loadCatalog(1)} aria-label="Buscar na loja"/>
          </div>
          {#if Object.keys(catalogData.counts || {}).length}
            <div class="chips" role="group" aria-label="Categorias">
              <button class="chip" class:active={catalogCat===''} on:click={() => { catalogCat=''; loadCatalog(1); }}>Todas <span class="muted">({catalogData.total ?? 0})</span></button>
              {#each Object.entries(catalogData.counts) as [cat, n]}
                <button class="chip" class:active={catalogCat===cat} on:click={() => { catalogCat=cat; loadCatalog(1); }}>{cat} <span class="muted">({n})</span></button>
              {/each}
            </div>
          {/if}
          {#if catalogErr}<div class="alert" role="alert">{catalogErr}</div>{/if}
          <p class="muted" aria-live="polite">{catalogLoading ? 'Atualizando…' : `${catalogData.total ?? 0} apps`}</p>
          {#if catalogData.apps?.length}
            <section class="grid">
              {#each catalogData.apps as app}
                <article class="panel store-card">
                  <div class="store-head">
                    {#if app.icon}<img src={app.icon} alt="" width="40" height="40" onerror="this.style.display='none'"/>{/if}
                    <div><h3>{app.name}</h3><p class="muted">{app.category || 'Aplicativo'}{app.installed ? ' · ✅ instalado' : ''}</p></div>
                  </div>
                  <button class="btn secondary" on:click={() => openDetail(app)}>{app.installed ? 'Ver detalhes / atualizar' : 'Ver detalhes'}</button>
                </article>
              {/each}
            </section>
            <nav class="pager" aria-label="Paginação da loja">
              <button class="btn secondary" disabled={catalogPage <= 1 || catalogLoading} on:click={() => loadCatalog(catalogPage - 1)}>← Anterior</button>
              <span class="muted">Página {catalogData.page ?? 1} de {catalogData.total_pages ?? 1}</span>
              <button class="btn secondary" disabled={catalogPage >= (catalogData.total_pages ?? 1) || catalogLoading} on:click={() => loadCatalog(catalogPage + 1)}>Próxima →</button>
            </nav>
          {:else}
            <section class="panel">{catalogLoading ? 'Carregando catálogo…' : 'Nenhum app encontrado com esses filtros.'}</section>
          {/if}
        {/if}

      {:else if route === '/alertas'}
        <section class="hero"><h1>Alertas</h1><p>Agrupados por tipo, só o que exige ação: containers parados, rotas sem resposta, disco e temperatura.</p></section>
        {#if alertGroups.length}
          {#each alertGroups as g}
            <div class="alert">
              <strong>▲ {g.title}</strong><br/><span class="muted">{g.action}</span>
              <details><summary>Ver itens ({g.items.length})</summary><ul>{#each g.items as item}<li>{item}</li>{/each}</ul></details>
            </div>
          {/each}
        {:else}<section class="panel"><h2>Nada exigindo ação</h2><p class="muted">Nenhum container parado, rota sem resposta, disco acima de 85% ou temperatura alta foi retornado agora.</p></section>{/if}
        <section class="panel"><h2>Discos (SMART)</h2>{#if smart?.available && smart.disks?.length}<pre>{JSON.stringify(smart.disks,null,2)}</pre>{:else}<p class="muted">{smart?.message || 'SMART não configurado ou sem dados ainda.'}</p>{/if}</section>

      {:else if route.startsWith('/app/')}
        <p><a href="#/apps">← Voltar aos aplicativos</a></p>
        {#if detailName}
          <AppGitops name={detailName} container={detail || null} route={detailRoute || null} on:changed={load} />
        {:else}<section class="panel"><h2>App não encontrado</h2><p class="muted">Nome de app ausente na rota.</p></section>{/if}

      {:else if route === '/arquivos'}
        <section class="hero"><h1>Arquivos</h1><p>Leitura da raiz de stacks, sem edição. Edição e terminal ficam no painel anterior, porque mudam o servidor.</p></section>
        <Arquivos />

      {:else if route === '/mais'}
        <section class="hero"><h1>Mais</h1><p>Aparência, temas encapsulados e estado da plataforma.</p></section>
        <section class="panel">
          <h2>Temas prontos</h2>
          <p class="muted">Toque num tema para aplicar na hora: fundo, papel de parede, acento e transparência mudam juntos. A escolha fica salva neste dispositivo. Temas são pacotes com manifesto e tokens validados; nenhum JavaScript de tema é executado.</p>
          <div class="theme-grid">
            {#each themes as t}
              <button class="theme-card" class:active={themeId===t.id} on:click={()=>selectTheme(t)}>
                <span class="swatch" style={`background-color:${t.tokens['--vl-bg']};${t.wallpaper && t.wallpaper!=='nenhum' ? `background-image:linear-gradient(160deg,transparent,${t.tokens['--vl-bg']}cc),url(/wallpapers/${t.wallpaper});` : ''}color:${t.tokens['--vl-text']};border-color:${t.tokens['--vl-border']}`}>
                  <span style={`color:${t.tokens['--vl-accent']}`}>▲</span>&nbsp;{t.name}
                </span>
                <strong>{t.name}</strong><br/><span class="muted">{t.description}</span>
              </button>
            {/each}
          </div>
          <p>
            <label class="btn secondary">Importar theme.json <input type="file" accept="application/json" on:change={importTheme} hidden/></label>
            <button class="btn secondary" on:click={exportTheme}>Exportar tema atual</button>
          </p>
          {#if themeMsg}<p aria-live="polite">{themeMsg}</p>{/if}
        </section>
        <div style="height:1rem"></div>
        <WallpaperPicker bind:wallpaper bind:blur bind:overlay bind:opacity />
        <section class="cards3" aria-label="Rede e ações do servidor">
          <article class="panel"><h3>Rede</h3>
            {#if network}
              <p><strong>LAN</strong> <code>{network.lan_ip}</code></p>
              <p><strong>Tailscale</strong> <code>{network.tailscale_ip || '—'}</code> <span class="muted small">{network.tailscale_status === 'connected' ? 'conectado' : 'não configurado'}</span></p>
              <p><strong>WAN</strong> <code>{network.wan_ip}</code></p>
            {:else}<p class="muted">{networkErr || 'Lendo rede…'}</p>{/if}
          </article>
          <article class="panel"><h3>Ações do servidor</h3>
            <p class="muted">Terminal, energia da máquina e deploy de stacks Komodo ficam no painel anterior. Mudam o servidor, então pedem confirmação lá.</p>
            <p><a class="btn secondary" href="/legado">Abrir painel anterior</a></p>
          </article>
          <article class="panel"><h3>Arquivos</h3>
            <p class="muted">Leitura de /srv/stacks, sem edição.</p>
            <p><a class="btn secondary" href="#/arquivos">Abrir arquivos</a></p>
          </article>
        </section>
        <section class="cards3">
          <article class="panel"><h3>Plataforma</h3><p class="muted">{health ? `API ${health.version} · domínio ${health.domain} · catálogo ${health.catalog_count}` : 'Sem dados ainda.'}</p></article>
          <article class="panel"><h3>Stacks Komodo</h3>
            {#if komodoState==='loading'}<p class="muted">Consultando Komodo…</p>
            {:else if stacks.length}<ul>{#each stacks as s}<li>{s.name} <span class="muted">{s.state}</span></li>{/each}</ul>
            {:else}<p class="muted">{komodoMsg || 'Komodo sem stacks retornadas.'}</p>{/if}
          </article>
          <article class="panel"><h3>Painel anterior</h3><p class="muted">O front anterior continua acessível em <a href="/legado">/legado</a> e não foi apagado.</p></article>
        </section>
      {/if}
    {/if}
  </main>
</div>
<nav class="bottom-nav" aria-label="Principal móvel">
  {#each links as [href,label,ico]}
    <a class:active={route===href || (href==='/apps' && route.startsWith('/app/'))} href={'#'+href} aria-current={route===href ? 'page' : undefined}>
      <span class="bn-ico" aria-hidden="true">{ico}</span>
      <span class="bn-label">{label}</span>
      {#if href==='/alertas' && alertGroups.length}<span class="bn-count" aria-label={`${alertGroups.length} grupos de alerta`}>{alertGroups.length}</span>{/if}
    </a>
  {/each}
</nav>
