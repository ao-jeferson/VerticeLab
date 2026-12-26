<script>
  import { Copy, Check, Code, Search, Sun, Moon, Monitor, Smartphone } from 'lucide-svelte';
  import SelfhIcon from '../components/SelfhIcon.svelte';
  import { pageSize } from '../../lib/page-size.js';
  import Loading from '../../components/Loading.svelte';
  import PageSize from '../../components/PageSize.svelte';
  import { api } from '../../lib/api.js';
  import { copyText } from '../../lib/clipboard.js';
  import { contrast, resolveTheme, toRgb, isHex } from '../../lib/contrast.js';
  import { themeState, resolvedTheme } from '../store.js';
  import { searchComponents } from '../kit/components.js';
  // Cada tela é importada duas vezes: como componente, para a prévia, e como texto, para copiar.
  import ListScreen from '../kit/ListScreen.svelte';
  import listCode from '../kit/ListScreen.svelte?raw';
  import FormScreen from '../kit/FormScreen.svelte';
  import formCode from '../kit/FormScreen.svelte?raw';
  import DetailScreen from '../kit/DetailScreen.svelte';
  import detailCode from '../kit/DetailScreen.svelte?raw';
  import StatesScreen from '../kit/StatesScreen.svelte';
  import statesCode from '../kit/StatesScreen.svelte?raw';

  const TABS = [['componentes', 'Componentes'], ['telas', 'Telas genéricas'], ['cores', 'Cores'], ['icones', 'Ícones']];
  const SCREENS = [
    { id: 'lista', name: 'Lista com filtro', use: 'Itens que se repetem: containers, usuários, backups.', view: ListScreen, code: listCode, file: 'ListScreen.svelte' },
    { id: 'formulario', name: 'Formulário', use: 'Criar ou editar algo, com validação e resposta ao salvar.', view: FormScreen, code: formCode, file: 'FormScreen.svelte' },
    { id: 'detalhe', name: 'Detalhe', use: 'Um item só, com estado, abas e indicadores.', view: DetailScreen, code: detailCode, file: 'DetailScreen.svelte' },
    { id: 'estados', name: 'Estados', use: 'Carregando, vazio, erro e pronto.', view: StatesScreen, code: statesCode, file: 'StatesScreen.svelte' },
  ];
  const TOKENS = [
    ['--vl-text', 'Texto principal'], ['--vl-text-muted', 'Texto secundário'], ['--vl-text-dim', 'Detalhes'],
    ['--vl-accent-text', 'Destaque em texto'], ['--vl-accent', 'Destaque em botões e barras'], ['--vl-on-accent', 'Texto sobre o destaque'],
    ['--vl-green', 'Tudo certo'], ['--vl-amber', 'Atenção'], ['--vl-red', 'Falha ou perigo'], ['--vl-blue', 'Informação'],
  ];

  let tab = 'componentes';
  let query = '';
  let screen = SCREENS[0];
  let phone = false;
  let previewMode = $themeState.mode;
  let openCode = '';
  let copied = '';
  let copyError = '';

  $: found = searchComponents(query);
  $: previewVars = Object.entries(resolveTheme({ ...$themeState, mode: previewMode, extremes: [] }).vars)
    .map(([k, v]) => `${k}: ${v}`).join('; ');

  // Contraste de cada cor contra o pior ponto do painel, com o papel de parede atual.
  $: tokens = TOKENS.map(([name, use]) => {
    const value = $resolvedTheme.vars[name];
    const on = name === '--vl-on-accent' ? [toRgb($resolvedTheme.vars['--vl-accent'])] : $resolvedTheme.backgrounds.panels;
    return { name, use, value, ratio: isHex(value) ? Math.min(...on.map((b) => contrast(toRgb(value), b))) : null };
  });

  async function copy(id, text) {
    copyError = '';
    if (!(await copyText(text))) { copyError = 'O navegador não deixou copiar. Abra o código e copie à mão.'; return; }
    copied = id;
    setTimeout(() => { if (copied === id) copied = ''; }, 1600);
  }

  // Ícones: busca no catálogo inteiro, uma página por vez.
  let iconQuery = '';
  let iconSize = pageSize('icones', 50);
  let icons = [], iconTotal = 0, iconPage = 0, iconBusy = false, iconError = '';
  let request = 0, timer;
  async function loadIcons(page) {
    const mine = ++request;
    iconBusy = true;
    iconError = '';
    try {
      const r = await api(`/api/catalog?per_page=${iconSize}&page=${page}&q=${encodeURIComponent(iconQuery.trim())}`);
      if (mine !== request) return;
      icons = page === 1 ? r.apps : [...icons, ...r.apps];
      iconTotal = r.total;
      iconPage = page;
    } catch {
      if (mine === request) iconError = 'Não foi possível buscar os ícones.';
    } finally {
      if (mine === request) iconBusy = false;
    }
  }
  function searchIcons() {
    clearTimeout(timer);
    timer = setTimeout(() => loadIcons(1), 250);
  }
  $: if (tab === 'icones' && !iconPage && !iconBusy && !iconError) loadIcons(1);
</script>

<section class="page">
  <div class="page-head">
    <h1>UI Kit &amp; Telas Genéricas</h1>
    <p>Peças prontas para criar telas novas. Veja funcionando, copie o código e adapte.</p>
  </div>

  <div class="panel vl-glass">
    <div class="vl-tabs" role="tablist" aria-label="Seções do UI Kit">
      {#each TABS as [id, label]}
        <button role="tab" aria-selected={tab === id} on:click={() => { tab = id; openCode = ''; }}>{label}</button>
      {/each}
    </div>
    {#if copyError}<div class="vl-alert vl-alert-red" role="alert">{copyError}</div>{/if}

    {#if tab === 'componentes' || tab === 'telas'}
      <div class="toolbar">
        {#if tab === 'componentes'}
          <label class="find"><Search size={14} /><input class="vl-input" type="search" placeholder="Buscar por nome ou classe" aria-label="Buscar componente" bind:value={query} /></label>
        {:else}
          <div class="group" role="group" aria-label="Tela">
            {#each SCREENS as s}
              <button class="vl-btn vl-btn-sm" class:on={screen === s} aria-pressed={screen === s} on:click={() => { screen = s; openCode = ''; }}>{s.name}</button>
            {/each}
          </div>
        {/if}
        <div class="group" role="group" aria-label="Prévia">
          <button class="vl-btn vl-btn-sm" class:on={previewMode === 'light'} aria-pressed={previewMode === 'light'} on:click={() => (previewMode = 'light')}><Sun size={13} /> Claro</button>
          <button class="vl-btn vl-btn-sm" class:on={previewMode === 'dark'} aria-pressed={previewMode === 'dark'} on:click={() => (previewMode = 'dark')}><Moon size={13} /> Escuro</button>
          {#if tab === 'telas'}
            <button class="vl-btn vl-btn-sm" class:on={!phone} aria-pressed={!phone} on:click={() => (phone = false)}><Monitor size={13} /> Computador</button>
            <button class="vl-btn vl-btn-sm" class:on={phone} aria-pressed={phone} on:click={() => (phone = true)}><Smartphone size={13} /> Celular</button>
          {/if}
        </div>
      </div>
    {/if}
  </div>

  {#if tab === 'componentes'}
    <div class="cards">
      {#each found as c (c.id)}
        <article class="panel vl-glass">
          <div class="card-head">
            <div><h3>{c.name}</h3><p>{c.use}</p></div>
            <div class="group">
              <button class="vl-btn vl-btn-sm" aria-expanded={openCode === c.id} on:click={() => (openCode = openCode === c.id ? '' : c.id)}><Code size={13} /> Código</button>
              <button class="vl-btn vl-btn-sm" on:click={() => copy(c.id, c.code)}>{#if copied === c.id}<Check size={13} /> Copiado{:else}<Copy size={13} /> Copiar{/if}</button>
            </div>
          </div>
          <div class="preview" class:stack={/vl-(alert|field|table|menu|stat|empty)/.test(c.code)} data-theme={previewMode} style={previewVars}>{@html c.code}</div>
          {#if openCode === c.id}<pre><code>{c.code}</code></pre>{/if}
        </article>
      {:else}
        <div class="panel vl-glass"><div class="vl-empty"><strong>Nada encontrado para "{query}"</strong><p>Tente o nome do componente ou uma classe, como vl-btn.</p></div></div>
      {/each}
    </div>
  {:else if tab === 'telas'}
    <div class="panel vl-glass">
      <div class="card-head">
        <div><h3>{screen.name}</h3><p>{screen.use}</p></div>
        <div class="group">
          <button class="vl-btn vl-btn-sm" aria-expanded={openCode === screen.id} on:click={() => (openCode = openCode === screen.id ? '' : screen.id)}><Code size={13} /> Código</button>
          <button class="vl-btn vl-btn-sm" on:click={() => copy(screen.id, screen.code)}>{#if copied === screen.id}<Check size={13} /> Copiado{:else}<Copy size={13} /> Copiar tela{/if}</button>
        </div>
      </div>
      <div class="preview screen" class:phone data-theme={previewMode} style={previewVars}>
        {#key screen}<svelte:component this={screen.view} />{/key}
      </div>
      <p class="hint">Arquivo: frontend/src/template/kit/{screen.file}</p>
      {#if openCode === screen.id}<pre><code>{screen.code}</code></pre>{/if}
    </div>
  {:else if tab === 'cores'}
    <div class="panel vl-glass">
      <p class="hint">Valores em uso agora, com o contraste no pior ponto do seu fundo. Texto precisa de 4,5:1; botões e barras, de 3:1. Clique para copiar.</p>
      <div class="tokens">
        {#each tokens as t (t.name)}
          <button class="token" on:click={() => copy(t.name, `var(${t.name})`)}>
            <span class="color" style="background: {t.value}"></span>
            <span class="token-text"><strong>{t.use}</strong><code>{copied === t.name ? 'Copiado' : t.name}</code></span>
            <span class="token-value">{t.value}{#if t.ratio}<br />{t.ratio.toFixed(1).replace('.', ',')}:1{/if}</span>
          </button>
        {/each}
      </div>
    </div>
  {:else}
    <div class="panel vl-glass">
      <div class="toolbar">
        <label class="find"><Search size={14} /><input class="vl-input" type="search" placeholder="Buscar em todo o catálogo" aria-label="Buscar ícone" bind:value={iconQuery} on:input={searchIcons} /></label>
        <PageSize list="icones" bind:value={iconSize} onChange={() => loadIcons(1)} />
        <span class="hint">{iconTotal} ícones. Clique para copiar o código.</span>
      </div>
      {#if iconError}<div class="vl-alert vl-alert-red" role="alert">{iconError} <button class="vl-btn vl-btn-sm" on:click={() => loadIcons(1)}>Tentar de novo</button></div>{/if}
      <div class="icons">
        {#each icons as app (app.id)}
          <button class="token" title={app.id} on:click={() => copy(app.id, `<SelfhIcon slug="${app.id}" size={28} alt="${app.name}" />`)}>
            <SelfhIcon slug={app.id} url={app.icon} size={28} alt="" />
            <span class="token-text"><strong>{app.name}</strong><code>{copied === app.id ? 'Copiado' : app.id}</code></span>
          </button>
        {:else}
          {#if !iconBusy && !iconError}<div class="vl-empty"><strong>Nenhum ícone encontrado</strong><p>Tente outra parte do nome.</p></div>{/if}
        {/each}
      </div>
      {#if iconBusy}<Loading text="Carregando ícones…" />
      {:else if icons.length < iconTotal}<button class="vl-btn more" on:click={() => loadIcons(iconPage + 1)}>Carregar mais</button>{/if}
    </div>
  {/if}
</section>

<style>
  .page { display: flex; flex-direction: column; gap: 16px; }
  .page-head h1 { margin: 0; font-size: 24px; }
  .page-head p { margin: 4px 0 0; font-size: 13px; color: var(--vl-text-muted); }
  .panel { padding: 16px; border-radius: var(--vl-radius-md); display: flex; flex-direction: column; gap: 14px; min-width: 0; height: auto; }
  .toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
  .find { display: flex; align-items: center; gap: 8px; flex: 0 1 300px; color: var(--vl-text-muted); }
  .group { display: flex; flex-wrap: wrap; gap: 6px; }
  .on { border-color: var(--vl-accent); background: var(--vl-accent-soft); color: var(--vl-accent-text); }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr)); gap: 16px; align-items: start; }
  .card-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
  .card-head .group { flex-wrap: nowrap; }
  .card-head h3 { margin: 0; font-size: 15px; }
  .card-head p, .hint { margin: 4px 0 0; font-size: 13px; color: var(--vl-text-muted); }
  .hint { margin: 0; }
  .preview { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 16px; border-radius: var(--vl-radius-sm); border: 1px solid var(--vl-border-strong); background: var(--vl-bg); color: var(--vl-text); color-scheme: dark; min-width: 0; }
  .preview[data-theme='light'] { color-scheme: light; }
  .preview.stack { flex-direction: column; flex-wrap: nowrap; align-items: stretch; }
  .preview.screen { display: block; padding: 20px; }
  .preview.phone { width: 390px; max-width: 100%; margin: 0 auto; border-radius: 24px; }
  pre { margin: 0; padding: 12px; max-height: 420px; overflow: auto; border-radius: var(--vl-radius-sm); border: 1px solid var(--vl-border); background: var(--vl-input-bg); font-size: 12px; line-height: 1.5; }
  .tokens, .icons { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 230px), 1fr)); gap: 10px; }
  .tokens { grid-template-columns: repeat(auto-fill, minmax(min(100%, 330px), 1fr)); }
  .icons > .vl-empty { grid-column: 1 / -1; }
  .token { display: flex; align-items: center; gap: 12px; padding: 10px; border: 1px solid var(--vl-border); border-radius: var(--vl-radius-sm); background: none; color: var(--vl-text); text-align: left; cursor: pointer; min-width: 0; }
  .token:hover { background: var(--vl-surface-hover); }
  .color { flex: none; width: 34px; height: 34px; border-radius: 8px; border: 1px solid var(--vl-border-strong); }
  .token-text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .token-text strong { font-size: 13px; }
  .token-text strong, .token-text code { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .token-text code, .token-value { font-size: 12px; color: var(--vl-text-muted); }
  .token-value { text-align: right; font-variant-numeric: tabular-nums; }
  .more { align-self: center; }
  /* No celular e na prévia do celular, onde a largura da janela não serve de medida. */
  :global(.mobile-shell) .card-head { flex-wrap: wrap; }
  :global(.mobile-shell) .card-head > :first-child { flex: 1 1 200px; }
</style>
