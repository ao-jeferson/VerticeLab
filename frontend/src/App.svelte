
<script>
  import { onMount } from 'svelte';
  import AppCard from './components/AppCard.svelte';
  import HealthBadge from './components/HealthBadge.svelte';
  import WallpaperPicker from './components/WallpaperPicker.svelte';
  import { api, apiPost } from './lib/api.js';
  import { applyTheme, validateTheme } from './lib/theme.js';
  import officialThemes from './lib/official-themes.json';

  let route = location.hash.replace('#','') || '/';
  let loading = true, error = '', needLogin = false, user = null;
  let containers = [], routes = [], system = null, catalog = [], stacks = [], smart = null, history = [], health = null;
  let search = '', catalogSearch = '';
  let username = '', password = '', loginError = '';
  let themes = [...officialThemes];
  let themeId = localStorage.getItem('vl-theme') || 'casa-escuro';
  let wallpaper = localStorage.getItem('vl-wallpaper') || '';
  let blur = Number(localStorage.getItem('vl-blur') || 0);
  let overlay = Number(localStorage.getItem('vl-overlay') || 0.18);
  let opacity = Number(localStorage.getItem('vl-opacity') || 0.9);
  let themeMsg = '';

  $: currentTheme = themes.find(t => t.id === themeId) || themes[0];
  $: if (currentTheme) { applyTheme(currentTheme); localStorage.setItem('vl-theme', themeId); }
  $: { localStorage.setItem('vl-wallpaper', wallpaper); localStorage.setItem('vl-blur', blur); localStorage.setItem('vl-overlay', overlay); localStorage.setItem('vl-opacity', opacity);
       document.documentElement.style.setProperty('--wp-blur', blur + 'px');
       document.documentElement.style.setProperty('--wp-overlay', overlay);
       document.documentElement.style.setProperty('--vl-panel-opacity', opacity); }
  $: filtered = containers.filter(c => c.name.toLowerCase().includes(search.toLowerCase()));
  $: alerts = [
    ...containers.filter(c => c.status !== 'running').map(c => ({title:`${c.name} está ${c.status}`, action:'Verifique o app ou inicie pelo painel atual.'})),
    ...routes.filter(r => !r.ok).map(r => ({title:`Rota ${r.host} não respondeu`, action:'Confira o container e o Traefik.'})),
    ...((system?.disks||[]).filter(d => d.percent >= 85).map(d => ({title:`Disco ${d.mount} em ${d.percent}%`, action:'Libere espaço ou amplie o armazenamento.'})))
  ];
  $: detailName = route.startsWith('/app/') ? decodeURIComponent(route.slice(5)) : '';
  $: detail = containers.find(c => c.name === detailName);
  $: detailRoute = routes.find(r => detailName.includes(r.name) || r.name.includes(detailName));

  function nav(){ route = location.hash.replace('#','') || '/'; }
  async function load(){
    loading = true; error = '';
    try {
      user = await api('/api/auth/me'); needLogin = false;
      const [h,c,r,s,cat,st,sm,hi] = await Promise.allSettled([
        api('/api/health'), api('/api/containers'), api('/api/routes'), api('/api/system'),
        api('/api/catalog?per_page=24'), api('/api/komodo/stacks'), api('/api/disks/smart'), api('/api/history')]);
      if (h.status==='fulfilled') health=h.value;
      if (c.status==='fulfilled') containers=c.value.containers||[];
      if (r.status==='fulfilled') routes=r.value.routes||[];
      if (s.status==='fulfilled') system=s.value;
      if (cat.status==='fulfilled') catalog=cat.value.apps||[];
      if (st.status==='fulfilled') stacks=st.value.stacks||[];
      if (sm.status==='fulfilled') smart=sm.value;
      if (hi.status==='fulfilled') history=hi.value.history||[];
    } catch(e) {
      if (e.status === 401) needLogin = true; else error = 'Não foi possível falar com a API do VerticeLab. O painel atual continua disponível na raiz do serviço.';
    } finally { loading = false; }
  }
  async function login(){
    loginError='';
    try { user = await apiPost('/api/auth/login', {username, password}); password=''; await load(); }
    catch(e){ loginError='Usuário ou senha inválidos, ou muitas tentativas. Aguarde e tente de novo.'; }
  }
  async function loadCatalog(){
    try { const d = await api(`/api/catalog?q=${encodeURIComponent(catalogSearch)}&per_page=24`); catalog=d.apps||[]; } catch(e){ error='Catálogo indisponível agora.'; }
  }
  function importTheme(e){
    const f=e.target.files[0]; if(!f) return;
    f.text().then(t=>{ try{ const m=JSON.parse(t); const v=validateTheme(m);
      if(!v.ok){ themeMsg='Tema recusado: '+v.errors.join('; '); return; }
      themes=[...themes.filter(x=>x.id!==m.id), m]; themeId=m.id; themeMsg=`Tema ${m.name} aplicado.`; }
      catch{ themeMsg='Tema recusado: arquivo não é um theme.json válido.'; } });
  }
  function exportTheme(){
    const blob=new Blob([JSON.stringify(currentTheme,null,2)],{type:'application/json'});
    const a=document.createElement('a'); a.href=URL.createObjectURL(blob); a.download='theme.json'; a.click(); URL.revokeObjectURL(a.href);
  }
  onMount(()=>{ window.addEventListener('hashchange',nav); load(); return ()=>window.removeEventListener('hashchange',nav); });
  const links=[['/','Início'],['/apps','Apps'],['/loja','Loja'],['/alertas','Alertas'],['/mais','Mais']];
</script>

{#if wallpaper}<div class="wallpaper" style={`background-image:url(${wallpaper})`}></div><div class="wallpaper-shade"></div>{/if}
<div class="shell">
  <aside class="side">
    <div class="brand"><span class="mark"></span> VerticeLab</div>
    <nav class="side-nav" aria-label="Principal">
      {#each links as [href,label]}<a class:active={route===href} href={'#'+href}>{label}{#if href==='/alertas' && alerts.length} ({alerts.length}){/if}</a>{/each}
    </nav>
    <p class="muted">Cosmos-like experience,<br/>GitOps-native underneath.</p>
    {#if user}<p class="muted">Olá, {user.username}</p>{/if}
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
      {#if error}<div class="alert" role="alert">{error}</div>{/if}

      {#if route === '/' || route === '/apps'}
        <section class="hero">
          <h1>{route==='/' ? 'Sua casa digital' : 'Aplicativos'}</h1>
          <p>O que está rodando, o que precisa de você e onde clicar. Git e detalhes técnicos ficam dentro de cada app.</p>
        </section>
        {#if route==='/' && alerts.length}
          <section aria-label="Alertas que exigem ação">
            {#each alerts.slice(0,3) as a}<div class="alert"><strong>{a.title}</strong><br/><span class="muted">{a.action}</span></div>{/each}
          </section>
          <section class="cards3">
            <article class="panel"><h3>Saúde do sistema</h3>{#if system}<p class="big">{system.cpu_percent_est ?? '—'}%</p><p class="muted">CPU · {system.mem_used_gb}/{system.mem_total_gb} GB de RAM{#if system.temp_c} · {system.temp_c}°C{/if}</p>{:else}<p class="muted">Sem dados ainda.</p>{/if}</article>
            <article class="panel"><h3>Armazenamento</h3>{#if system?.disks?.length}{#each system.disks as d}<p><strong>{d.used_gb}/{d.total_gb} GB</strong> <span class="muted">{d.mount} · {d.percent}%</span></p>{/each}{:else}<p class="muted">Sem dados ainda.</p>{/if}</article>
            <article class="panel"><h3>Backup</h3><p class="muted">Não configurado nesta interface: ainda não há API de backup/Kopia. Nenhum estado de backup é inventado aqui.</p></article>
          </section>
        {/if}
        <input class="search" placeholder="Buscar aplicativo…" bind:value={search} aria-label="Buscar aplicativo"/>
        {#if filtered.length}<section class="grid">{#each filtered as app}<AppCard {app}/>{/each}</section>
        {:else}<section class="panel"><h2>Nenhum aplicativo encontrado</h2><p class="muted">Sem containers retornados pela API, ou a busca não encontrou nada.</p></section>{/if}

      {:else if route === '/loja'}
        <section class="hero"><h1>Loja</h1><p>Catálogo real retornado pela API. Instalar continua pelo fluxo atual até a Fase 5 provar a instalação GitOps nesta interface.</p></section>
        <input class="search" placeholder="Buscar na loja…" bind:value={catalogSearch} on:input={loadCatalog} aria-label="Buscar na loja"/>
        {#if catalog.length}<section class="grid">{#each catalog as app}
          <article class="panel"><h3>{app.name}</h3><p class="muted">{app.category || 'Aplicativo'}{app.installed ? ' · já instalado' : ''}</p></article>
        {/each}</section>{:else}<section class="panel">Catálogo vazio ou indisponível agora.</section>{/if}

      {:else if route === '/alertas'}
        <section class="hero"><h1>Alertas</h1><p>Só aparece o que exige ação, derivado de containers, rotas e disco reais.</p></section>
        {#if alerts.length}{#each alerts as a}<div class="alert"><strong>{a.title}</strong><br/><span class="muted">{a.action}</span></div>{/each}
        {:else}<section class="panel"><h2>Nada exigindo ação</h2><p class="muted">Nenhum container parado, rota sem resposta ou disco acima de 85% foi retornado agora.</p></section>{/if}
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
          <p class="muted">Toque num tema para aplicar na hora. A escolha fica salva neste dispositivo. Temas são pacotes com manifesto e tokens validados; nenhum JavaScript de tema é executado.</p>
          <div class="theme-grid">
            {#each themes as t}
              <button class="theme-card" class:active={themeId===t.id} on:click={()=>{themeId=t.id; if(t.wallpaper && t.wallpaper!=='nenhum') wallpaper='/wallpapers/'+t.wallpaper;}}>
                <span class="swatch" style={`background:${t.tokens['--vl-bg']};color:${t.tokens['--vl-text']};border-color:${t.tokens['--vl-border']}`}>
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
          <article class="panel"><h3>Stacks Komodo</h3>{#if stacks.length}<ul>{#each stacks as s}<li>{s.name} <span class="muted">{s.state}</span></li>{/each}</ul>{:else}<p class="muted">Komodo sem stacks retornadas ou não configurado.</p>{/if}</article>
          <article class="panel"><h3>Painel atual</h3><p class="muted">O front anterior continua acessível e não foi apagado nesta entrega.</p></article>
        </section>
      {/if}
    {/if}
  </main>
</div>
<nav class="bottom-nav" aria-label="Principal móvel">
  {#each links as [href,label]}<a class:active={route===href} href={'#'+href}>{label}{#if href==='/alertas' && alerts.length} ({alerts.length}){/if}</a>{/each}
</nav>
