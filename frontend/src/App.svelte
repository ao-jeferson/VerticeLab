<style>
  .install{display:grid;gap:.75rem;margin-bottom:1rem}
  .install-head{display:flex;justify-content:space-between;align-items:center;gap:.6rem}
  .install-head h2{margin:0;font-size:1.15rem}
  .install-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:.6rem}
  .install-checks{display:flex;flex-wrap:wrap;gap:1rem}
  .install label{display:grid;gap:.3rem;font-size:.85rem}
  .install label.check{display:flex;align-items:center;gap:.45rem}
  .install input:not([type=checkbox]),.install select,.install textarea{font:inherit;padding:.45rem .6rem;border-radius:.5rem;border:1px solid var(--vl-border);background:var(--vl-surface-muted);color:var(--vl-text);min-width:0}
  .install textarea{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.8rem}
  .install-row{display:flex;flex-wrap:wrap;align-items:center;gap:.6rem}
  .install .btn:disabled{opacity:.5;cursor:not-allowed}
  .install .err{color:#f87171;margin:0}
  .install .ok{color:#4ade80;margin:0}
</style>

<script>
  import { onMount } from 'svelte';
  import AppCard from './components/AppCard.svelte';
  import HealthBadge from './components/HealthBadge.svelte';
  import WallpaperPicker from './components/WallpaperPicker.svelte';
  import SetupWizard from './components/SetupWizard.svelte';
  import { api, apiPost } from './lib/api.js';
  import { applyTheme, validateTheme } from './lib/theme.js';
  import officialThemes from './lib/official-themes.json';

  let route = location.hash.replace('#','') || '/';
  let loading = true, error = '', needLogin = false, user = null;
  // Estado do assistente de primeiro uso (/api/setup/status). Só bloqueia quando o banco responde.
  let setup = null;
  $: setupPending = !!user && !!setup && setup.db_ok && !setup.complete;
  let containers = [], routes = [], system = null, catalog = [], stacks = [], smart = null, history = [], health = null;
  let komodoState = 'idle', komodoMsg = '';
  let search = '', catalogSearch = '';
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
    loading = true; error = '';
    try {
      user = await api('/api/auth/me'); needLogin = false;
      setup = await api('/api/setup/status').catch(() => null);
      // Reativo ($:) ainda não foi recalculado aqui dentro: checa direto.
      if (setup && setup.db_ok && !setup.complete) return;
      // Komodo NÃO entra na carga inicial: só é consultado na tela Mais,
      // para a tela Casa não gerar 503 no console quando ele está fora.
      const [h,c,r,s,cat,sm,hi] = await Promise.allSettled([
        api('/api/health'), api('/api/containers'), api('/api/routes'), api('/api/system'),
        api('/api/catalog?per_page=24'), api('/api/disks/smart'), api('/api/history')]);
      if (h.status==='fulfilled') health=h.value;
      if (c.status==='fulfilled') containers=c.value.containers||[];
      if (r.status==='fulfilled') routes=r.value.routes||[];
      if (s.status==='fulfilled') system=s.value;
      if (cat.status==='fulfilled') catalog=cat.value.apps||[];
      if (sm.status==='fulfilled') smart=sm.value;
      if (hi.status==='fulfilled') history=hi.value.history||[];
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
  async function login(){
    loginError='';
    try { user = await apiPost('/api/auth/login', {username, password}); password=''; await load(); }
    catch(e){ loginError='Usuário ou senha inválidos, ou muitas tentativas. Aguarde e tente de novo.'; }
  }
  async function loadCatalog(){
    try { const d = await api(`/api/catalog?q=${encodeURIComponent(catalogSearch)}&per_page=24`); catalog=d.apps||[]; } catch(e){ error='Catálogo indisponível agora.'; }
  }
  // Instalação pela Loja: o compose é gerado pela API (preview), mostrado, e só vai ao Git após confirmação.
  const DEFAULT_ENV = 'TZ=America/Sao_Paulo\nPUID=1000\nPGID=1000';
  let installApp = null, installForm = null, installCompose = '', previewedKey = '';
  let installBusy = false, installErr = '', installDone = '', installConfirm = false;
  $: installKey = installForm ? JSON.stringify(installForm) : '';
  $: installStale = !installCompose || installKey !== previewedKey;
  function openInstall(app){
    installApp = app; installDone = ''; installErr = ''; installConfirm = false; installCompose = ''; previewedKey = '';
    installForm = { app_id: app.id, image: app.image || `${app.id}:latest`, port: app.port || 8080,
      subdomain: app.id, auth_mode: 'auth', rate_limit: false, with_postgres: false, env_vars: DEFAULT_ENV };
    refreshPreview();
  }
  function closeInstall(){ installApp = null; installForm = null; installCompose = ''; previewedKey = ''; installErr = ''; installDone = ''; installConfirm = false; }
  async function refreshPreview(){
    if (!installForm) return;
    installErr = ''; installDone = '';
    const key = JSON.stringify(installForm);
    try { const d = await apiPost('/api/publish/preview', installForm); installCompose = d.compose; previewedKey = key; }
    catch(e){ installCompose = ''; previewedKey = ''; installErr = e.message || 'Não foi possível gerar o compose.'; }
  }
  async function publishInstall(){
    if (installStale || installBusy || !installConfirm) return;
    installBusy = true; installErr = '';
    try { const d = await apiPost('/api/publish', installForm); installDone = d.message; installConfirm = false; await loadCatalog(); }
    catch(e){ installErr = e.message || 'Falha ao publicar.'; }
    finally { installBusy = false; }
  }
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
    {:else if setupPending}
      <SetupWizard {user} status={setup} on:done={() => { setup = { ...setup, complete: true }; load(); }} />
    {:else}
      <div class="topbar">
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
              <div class="label">CPU</div>
              <div class="value">{system?.cpu_percent_est ?? '—'}<small>%</small></div>
              <div class="sub">{system ? 'uso estimado agora' : 'sem dados ainda'}</div>
              {#if system?.cpu_percent_est != null}<div class="bar"><i style={`width:${Math.min(100, system.cpu_percent_est)}%`}></i></div>{/if}
            </article>
            <article class="metric">
              <div class="label">Memória</div>
              <div class="value">{system ? system.mem_used_gb : '—'}<small>{system ? ` / ${system.mem_total_gb} GB` : ''}</small></div>
              <div class="sub">{memPercent != null ? `${memPercent}% em uso` : 'sem dados ainda'}</div>
              {#if memPercent != null}<div class="bar"><i style={`width:${memPercent}%`}></i></div>{/if}
            </article>
            <article class="metric" class:attention={system?.temp_c >= 80}>
              <div class="label">Temperatura</div>
              <div class="value">{system?.temp_c ?? '—'}<small>°C</small></div>
              <div class="sub">{#if system?.temp_c >= 80}<span class="attention-text">▲ Atenção: temperatura alta</span>{:else if system?.temp_c}dentro do esperado{:else}sem sensor retornado{/if}</div>
            </article>
            <article class="metric" class:attention={mainDisk?.percent >= 85}>
              <div class="label">Armazenamento</div>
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
          <section class="grid">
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
        <section class="hero"><h1>Loja</h1><p>Instalar gera o docker-compose, mostra antes e só envia ao Git e ao Komodo depois da sua confirmação.</p></section>
        {#if installApp && installForm}
          <section class="panel install" aria-labelledby="install-title">
            <div class="install-head"><h2 id="install-title">Instalar {installApp.name}</h2><button class="btn secondary" on:click={closeInstall}>Fechar</button></div>
            <div class="install-grid">
              <label>Subdomínio<input bind:value={installForm.subdomain} /></label>
              <label>Porta interna<input type="number" bind:value={installForm.port} /></label>
              <label>Acesso<select bind:value={installForm.auth_mode}><option value="auth">Protegido (Authelia)</option><option value="public">Aberto (público)</option></select></label>
            </div>
            <div class="install-checks">
              <label class="check"><input type="checkbox" bind:checked={installForm.rate_limit}/> Rate limit (Traefik)</label>
              <label class="check"><input type="checkbox" bind:checked={installForm.with_postgres}/> Incluir Postgres 16</label>
            </div>
            <label>Variáveis de ambiente (.env.example)<textarea rows="3" bind:value={installForm.env_vars}></textarea></label>
            <div class="install-row"><button class="btn secondary" on:click={refreshPreview}>Gerar compose de novo</button>{#if installStale && installCompose}<span class="muted">Formulário mudou: gere o compose de novo antes de publicar.</span>{/if}</div>
            <label>docker-compose.yml gerado (somente leitura)<textarea rows="12" readonly value={installCompose}></textarea></label>
            {#if installErr}<p class="err" role="alert">{installErr}</p>{/if}
            {#if installDone}<p class="ok" role="status">{installDone}</p>{:else}
              <label class="check"><input type="checkbox" bind:checked={installConfirm}/> Entendo que isto grava a stack no Git e envia para o Komodo fazer o deploy.</label>
              <div class="install-row"><button class="btn" disabled={installStale || installBusy || !installConfirm} on:click={publishInstall}>{installBusy ? 'Publicando…' : 'Publicar no Git e no Komodo'}</button></div>
            {/if}
          </section>
        {/if}
        <input class="search" placeholder="Buscar na loja…" bind:value={catalogSearch} on:input={loadCatalog} aria-label="Buscar na loja"/>
        {#if catalog.length}<section class="grid">{#each catalog as app}
          <article class="panel">
            <h3>{app.name}</h3>
            <p class="muted">{app.category || 'Aplicativo'}{app.installed ? ' · já instalado' : ''}</p>
            <button class="btn" on:click={() => openInstall(app)}>{app.installed ? 'Reaplicar stack' : 'Instalar'}</button>
          </article>
        {/each}</section>{:else}<section class="panel">Catálogo vazio ou indisponível agora.</section>{/if}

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
        {#if detail}
          <section class="hero"><h1>{detail.name}</h1><p><HealthBadge state={detail.status}/> <span class="muted">Stack {detail.stack} · imagem {detail.image}</span></p></section>
          <section class="cards3">
            <article class="panel"><h3>Rota</h3>{#if detail.url || detailRoute}<p><a href={detail.url || detailRoute.url} target="_blank" rel="noreferrer">{detail.url || detailRoute.url}</a></p><p class="muted">Healthcheck da rota: {detailRoute ? (detailRoute.ok ? 'respondeu' : 'não respondeu') : 'sem dado de rota'}.</p>{:else}<p class="muted">Sem rota pública retornada pela API.</p>{/if}</article>
            <article class="panel"><h3>GitOps</h3><p class="muted">Commit, drift, deploy e rollback por app ainda não têm API. Esta tela não inventa esses dados; a Fase 3 depende dessa lacuna.</p>
            {#if history.length}<h4>Histórico recente do repositório</h4><ul>{#each history.slice(0,5) as h}<li><code>{h.hash}</code> {h.message} <span class="muted">{h.date}</span></li>{/each}</ul>{/if}</article>
            <article class="panel"><h3>Backup</h3><p class="muted">Sem API de backup por app ainda. Último backup e restore testado: não configurado.</p></article>
          </section>
          <section class="panel"><h3>Redes Docker Compose</h3><p>{detail.networks?.join(', ') || 'Sem redes retornadas.'}</p></section>
        {:else}<section class="panel"><h2>App não encontrado</h2><p class="muted">A API não retornou um container com esse nome.</p></section>{/if}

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
  {#each links as [href,label]}
    <a class:active={route===href} href={'#'+href}>{label}{#if href==='/alertas' && alertGroups.length} ({alertGroups.length}){/if}</a>
  {/each}
</nav>
