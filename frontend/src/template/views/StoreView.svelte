<script>
  import { copyText } from '../../lib/clipboard.js';
  import { onDestroy, onMount } from 'svelte';
  import { ArrowLeft, Search, ShoppingBag, Copy } from 'lucide-svelte';
  import SelfhIcon from '../components/SelfhIcon.svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { deployResult, waitDeploy } from '../../lib/deploy.js';
  import { installDefaults, installFromPublished, installPayload, publishTone, catalogQuery } from '../../lib/store-install.js';
  import Loading from '../../components/Loading.svelte';
  import InstallAdvanced from '../../components/InstallAdvanced.svelte';
  import InstallRows from '../../components/InstallRows.svelte';
  import DataWarning from '../../components/DataWarning.svelte';
  import AppSuggestions from '../../components/AppSuggestions.svelte';
  import { storeApp } from '../store.js';

  // Leva à tela do app publicado (cada layout tem a sua navegação).
  export let onOpenApps = () => {};

  let list = null, listError = '', loading = false;
  let q = '', category = '', page = 1;
  let request = 0, timer;
  let suggestions = null; // sorteadas ao entrar na Loja; filtrar ou voltar de um app não troca

  async function load(nextPage = 1) {
    clearTimeout(timer);
    const id = ++request;
    page = nextPage;
    loading = true;
    try {
      const data = await api(catalogQuery({ q, category, page }));
      if (id !== request) return; // uma busca mais nova já saiu
      list = data;
      listError = '';
    } catch (e) {
      if (id === request) listError = `Catálogo indisponível agora: ${e.message}`;
    } finally {
      if (id === request) loading = false;
    }
  }
  function onSearch() {
    clearTimeout(timer);
    timer = setTimeout(() => load(1), 250);
  }
  function pick(cat) {
    category = cat;
    load(1);
  }
  onMount(() => {
    load(1);
  });
  onDestroy(() => clearTimeout(timer));

  $: categories = Object.entries(list?.counts ?? {}).filter(([name]) => name);

  // Instalação: gera o compose, mostra, e só envia ao Git com um segundo clique.
  let app = null, detail = null, form = null;
  let dataWarning = null, risks = [], reading = false;
  let compose = '', previewed = '', busy = '', error = '', result = null, copied = false;
  // As confirmações não mudam o compose: ficam fora da comparação com a revisão.
  $: payloadKey = app && form ? JSON.stringify(installPayload(app, { ...form, accept_data_loss: false, accept_risks: false })) : '';
  $: ready = !!compose && payloadKey === previewed;
  // Instalação só por IP: sem subdomínio nem rota, cada app recebe uma porta do servidor.
  $: byIp = list?.domain === '';
  $: if (byIp && form && form.auth_mode !== 'public') form.auth_mode = 'public';
  $: host = form ? `${form.subdomain.trim().toLowerCase() || app.id}.${list?.domain ?? 'seu domínio'}` : '';

  function open(item) {
    app = item;
    form = installDefaults(item);
    detail = null; dataWarning = null; risks = []; reading = true; compose = ''; previewed = ''; busy = ''; error = ''; result = null; copied = false;
    window.scrollTo({ top: 0 });
    api(`/api/catalog/${encodeURIComponent(item.id)}`)
      .then((d) => { if (app === item) detail = d; })
      .catch(() => { if (app === item) detail = {}; });
    // Publicado antes: abre com as escolhas que estão no Git, para não perder nenhuma ao publicar de novo.
    api(`/api/apps/${encodeURIComponent(item.id)}/options`)
      .then((r) => { if (app === item && r.current) form = installFromPublished(item, r.current); })
      .catch((e) => { if (app === item) error = `Não foi possível ler a instalação atual deste app. ${e.message}`; })
      .finally(() => { if (app === item) reading = false; });
  }
  // Escolhido no Início ou na busca, também com a Loja já aberta.
  $: if ($storeApp) { open($storeApp); storeApp.set(null); }
  function close() {
    app = null;
    form = null;
  }

  async function preview() {
    const item = app, key = payloadKey;
    busy = 'preview'; error = ''; result = null; copied = false;
    try {
      const r = await apiPost('/api/publish/preview', JSON.parse(key));
      if (app !== item) return;
      compose = r.compose;
      dataWarning = r.data_warning;
      risks = r.risks ?? [];
      form.accept_risks = false;
      previewed = key;
    } catch (e) {
      if (app === item) { compose = ''; error = e.message; }
    } finally {
      if (app === item) busy = '';
    }
  }

  async function publish() {
    if (!ready || busy) return;
    const item = app;
    busy = 'publish'; error = '';
    try {
      const r = await apiPost('/api/publish', { ...JSON.parse(previewed), accept_data_loss: form.accept_data_loss, accept_risks: form.accept_risks });
      suggestions = suggestions?.filter((a) => a.id !== item.id) ?? null;
      if (app !== item) return;
      // O Komodo instala em segundo plano: só é sucesso quando ele termina sem erro.
      if (r.update_id) {
        busy = 'install';
        const deploy = await waitDeploy(r.update_id, () => app === item);
        if (app !== item) return;
        const done = deployResult(r, deploy, app.name);
        // Na falha o formulário continua aberto, para corrigir e publicar de novo.
        if (done.failed) error = done.message;
        else result = done;
      } else result = r;
    } catch (e) {
      if (app === item) error = e.message;
    } finally {
      if (app === item) busy = '';
    }
  }

  async function copy() {
    copied = await copyText(compose);
    if (!copied) error = 'Não foi possível copiar. Selecione o texto e copie manualmente.';
  }
</script>

<section class="store">
  {#if app}
    <div>
      <button class="vl-btn vl-btn-sm" type="button" disabled={busy === 'publish'} on:click={close}><ArrowLeft size={14} /> Voltar à Loja</button>
    </div>

    <div class="st-panel vl-glass">
      <div class="st-app-head">
        <SelfhIcon slug={app.id} size={44} alt="" />
        <div>
          <h1>{app.name}</h1>
          <p class="st-muted">{app.category} · {app.id}</p>
        </div>
      </div>
      <p class="st-desc">{#if detail}{detail.description || 'Sem descrição no catálogo.'}{:else}<Loading inline text="Carregando detalhes…" />{/if}</p>
      {#if detail && !detail.description}
        <p class="st-note">Este app não está entre os destaques: imagem, porta e pasta de dados são palpites. Se a pasta de dados estiver errada, o app perde tudo ao ser atualizado. Confira na documentação dele antes de publicar.</p>
      {/if}
      {#if app.installed}
        <p class="st-note">Parece já estar instalado. Publicar de novo substitui o docker-compose.yml dele no Git, e as escolhas abaixo já vêm dele. Outros ajustes feitos à mão no arquivo e o geoblock são perdidos.</p>
      {/if}
    </div>

    <form class="st-panel vl-glass" on:submit|preventDefault={preview} aria-label={`Instalar ${app.name}`}>
      <h2>Instalar</h2>
      <fieldset disabled={!!busy || !!result || reading}>
        <div class="st-fields">
          <label>Imagem Docker<input class="vl-input" bind:value={form.image} required /></label>
          <label>Porta interna<input class="vl-input" type="number" min="1" max="65535" bind:value={form.port} required /></label>
          {#if byIp && form.options.network !== 'host'}
          <label>Porta no servidor<input class="vl-input" type="number" min="1" max="65535" placeholder="Automática" bind:value={form.options.host_port} /></label>
          {/if}
          {#if !byIp}
          <label>Subdomínio<input class="vl-input" bind:value={form.subdomain} placeholder={app.id} autocapitalize="none" /></label>
          <label>Acesso
            <select class="vl-select" bind:value={form.auth_mode}>
              <option value="auth">Com login (Authelia)</option>
              <option value="public">Público, sem login</option>
            </select>
          </label>
          {/if}
        </div>
        <p class="st-muted">
          {#if byIp}
            Sem domínio, o app abre pelo IP do servidor em uma porta livre ou na que você escolher, sem tela de login na frente. O endereço aparece ao publicar.
          {:else}
          Endereço: <code>{host}</code>.
          {form.auth_mode === 'auth' ? 'O VerticeLab não instala o Authelia: sem ele no Traefik, a rota não abre.' : 'Qualquer pessoa com o endereço chega à tela do app.'}
          {/if}
        </p>
        {#if !byIp}<label class="st-check"><input type="checkbox" bind:checked={form.rate_limit} /> Limitar requisições (rate limit)</label>{/if}
        <label class="st-check"><input type="checkbox" bind:checked={form.with_postgres} /> Incluir Postgres 16</label>
        {#if form.with_postgres}
          <p class="st-muted">O banco precisa de uma senha: inclua abaixo a variável <code>{app.id.toUpperCase().replaceAll('-', '_')}_DB_PASSWORD</code>, marcada como Senha. No app, use o servidor <code>{app.id}-db</code>, com banco e usuário <code>{app.id}</code>.</p>
        {/if}
        <label>Pastas de dados no container (uma por linha)
          <textarea class="vl-input st-code" rows="2" bind:value={form.volumes}></textarea>
        </label>
        <p class="st-muted">Só o que está nestas pastas continua no servidor quando o app é atualizado. Elas ficam em <code>/srv/stacks/{app.id}</code>.</p>
        <InstallRows title="Variáveis" hint="Configurações que o app recebe, como fuso horário. Marque Senha para o valor ficar só no Komodo, fora do Git; em branco, vale a que já está lá." add="Incluir variável" blank={{ name: '', value: '', secret: false }} bind:rows={form.options.env} let:i>
          <input class="vl-input st-code" placeholder="NOME" aria-label="Nome da variável" autocapitalize="none" spellcheck="false" bind:value={form.options.env[i].name} />
          {#if form.options.env[i].secret}
            <input class="vl-input st-code" type="password" placeholder="Senha" aria-label="Valor da variável" autocomplete="new-password" bind:value={form.options.env[i].value} />
          {:else}
            <input class="vl-input st-code" placeholder="valor" aria-label="Valor da variável" autocapitalize="none" spellcheck="false" bind:value={form.options.env[i].value} />
          {/if}
          <label><input type="checkbox" bind:checked={form.options.env[i].secret} /> Senha</label>
        </InstallRows>
        <InstallAdvanced bind:options={form.options} port={form.port} hasDomain={!byIp} />
        <div>
          <button class="vl-btn" class:vl-btn-primary={!ready} type="submit">{#if busy === 'preview'}<Loading inline text="Gerando…" />{:else}{ready ? 'Gerar de novo' : 'Revisar instalação'}{/if}</button>
        </div>
      </fieldset>
      {#if error && !compose}<p class="st-msg st-err" role="alert">{error}</p>{/if}
    </form>

    {#if compose}
      <div class="st-panel vl-glass">
        <div class="st-row">
          <h2>docker-compose.yml</h2>
          <button class="vl-btn vl-btn-sm" type="button" on:click={copy}><Copy size={14} /> {copied ? 'Copiado' : 'Copiar'}</button>
        </div>
        <pre class="st-code">{compose}</pre>
        {#if error}<p class="st-msg st-err" role="alert">{error}</p>{/if}
        {#if result}
          <p class="st-msg {publishTone(result) === 'warn' ? 'st-warn' : 'st-ok'}" role="status">
            {result.message}
            {#if result.url}<span class="st-address">Endereço: <a href={result.url} target="_blank" rel="noopener">{result.url}</a></span>{/if}
          </p>
          <div class="st-actions">
            <button class="vl-btn vl-btn-primary" type="button" on:click={() => onOpenApps(app.id)}>Ver em Apps</button>
            <button class="vl-btn" type="button" on:click={close}>Voltar à Loja</button>
          </div>
        {:else if ready}
          {#if dataWarning}
            <DataWarning name={app.id} warning={dataWarning} />
            <label class="st-check"><input type="checkbox" bind:checked={form.accept_data_loss} /> Já copiei os dados, ou não preciso deles</label>
          {/if}
          {#if risks.length}
            <div class="st-note" role="alert">
              <strong>Este app terá acesso ao servidor</strong>
              <ul>{#each risks as risk}<li>{risk}</li>{/each}</ul>
            </div>
            <label class="st-check"><input type="checkbox" bind:checked={form.accept_risks} /> Entendi e confio neste app</label>
          {/if}
          <p class="st-muted">Publicar grava este arquivo no repositório Git e pede o deploy ao Komodo.</p>
          <div>
            <button class="vl-btn vl-btn-primary" type="button" disabled={!!busy || (!!dataWarning && !form.accept_data_loss) || (risks.length > 0 && !form.accept_risks)} on:click={publish}>{#if busy === 'publish'}<Loading inline text="Publicando…" />{:else if busy === 'install'}<Loading inline text="Instalando…" />{:else}Publicar {app.name}{/if}</button>
          </div>
        {:else}
          <p class="st-msg st-warn">O formulário mudou. Revise a instalação de novo antes de publicar.</p>
        {/if}
      </div>
    {/if}
  {:else}
    <div>
      <h1>Loja</h1>
      <p class="st-muted">Escolha um app, revise o docker-compose e publique pelo Git.</p>
    </div>

    <label class="st-search">
      <Search size={16} />
      <input class="vl-input" type="search" placeholder="Buscar na Loja…" aria-label="Buscar na Loja" bind:value={q} on:input={onSearch} />
    </label>

    {#if categories.length}
      <div class="st-chips" role="group" aria-label="Categorias">
        <button type="button" class:active={category === ''} aria-pressed={category === ''} on:click={() => pick('')}>Todas ({list.counts['']})</button>
        {#each categories as [name, count]}
          <button type="button" class:active={category === name} aria-pressed={category === name} on:click={() => pick(name)}>{name} ({count})</button>
        {/each}
      </div>
    {/if}

    {#if !q && !category && page === 1}
      <AppSuggestions bind:apps={suggestions} onPick={open} />
      <h2>Catálogo</h2>
    {/if}

    {#if listError}
      <div class="st-msg st-err" role="alert">{listError} <button class="vl-btn vl-btn-sm" type="button" on:click={() => load(page)}>Tentar de novo</button></div>
    {/if}
    {#if loading && !list}<Loading text="Carregando catálogo…" />{:else}<p class="st-muted" aria-live="polite">{#if loading}<Loading inline text="Carregando catálogo…" />{:else}{list ? `${list.total} apps` : ''}{/if}</p>{/if}

    {#if list?.apps.length}
      <div class="st-grid">
        {#each list.apps as item (item.id)}
          <button class="st-card vl-glass" type="button" on:click={() => open(item)}>
            <SelfhIcon slug={item.id} size={34} alt="" />
            <span class="st-card-text">
              <strong>{item.name}</strong>
              <span class="st-muted">{item.category}</span>
            </span>
            {#if item.installed}<span class="vl-badge vl-badge-green">Instalado</span>{/if}
          </button>
        {/each}
      </div>
      <nav class="st-pager" aria-label="Páginas da Loja">
        <button class="vl-btn vl-btn-sm" type="button" disabled={page <= 1 || loading} on:click={() => load(page - 1)}>Anterior</button>
        <span class="st-muted">Página {list.page} de {list.total_pages}</span>
        <button class="vl-btn vl-btn-sm" type="button" disabled={page >= list.total_pages || loading} on:click={() => load(page + 1)}>Próxima</button>
      </nav>
    {:else if list && !loading}
      <div class="st-panel vl-glass st-empty"><ShoppingBag size={22} /> Nenhum app encontrado com esses filtros.</div>
    {/if}
  {/if}
</section>

<style>
  .store { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
  h1 { margin: 0; font-size: 24px; }
  h2 { margin: 0; font-size: 16px; }
  p { margin: 0; }
  .st-muted { font-size: 12.5px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .st-desc { font-size: 13.5px; }

  .st-search { position: relative; display: block; color: var(--vl-text-muted); }
  .st-search :global(svg) { position: absolute; left: 12px; top: 50%; transform: translateY(-50%); z-index: 1; }
  .st-search input { padding-left: 36px; background: var(--vl-surface-solid); }

  .st-chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .st-chips button {
    padding: 6px 12px; border-radius: 999px; font-size: 12px; cursor: pointer; white-space: nowrap;
    border: 1px solid var(--vl-border-strong); background: var(--vl-surface); color: var(--vl-text);
  }
  .st-chips button.active { background: var(--vl-accent); border-color: transparent; color: var(--vl-on-accent); }

  .st-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 12px; }
  .st-card {
    display: flex; align-items: center; gap: 12px; padding: 14px; border-radius: 14px;
    color: var(--vl-text); text-align: left; cursor: pointer; min-width: 0;
  }
  .st-card:hover { background: var(--vl-surface-hover); border-color: var(--vl-accent); }
  .st-card-text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .st-card-text strong { font-size: 14px; overflow-wrap: anywhere; }

  .st-pager { display: flex; align-items: center; justify-content: center; gap: 12px; }
  .vl-btn:disabled { opacity: 0.5; cursor: not-allowed; }

  .st-panel { padding: 16px; border-radius: 14px; display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .st-empty { align-items: center; color: var(--vl-text-muted); }
  .st-app-head { display: flex; align-items: center; gap: 14px; }
  .st-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .st-actions { display: flex; flex-wrap: wrap; gap: 8px; }

  fieldset { border: 0; margin: 0; padding: 0; min-width: 0; display: flex; flex-direction: column; gap: 12px; }
  .st-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
  form label { display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; }
  .st-panel label.st-check { flex-direction: row; align-items: center; gap: 8px; font-size: 13.5px; }
  .st-code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
  pre { margin: 0; padding: 12px; border-radius: 10px; overflow: auto; max-height: 420px; border: 1px solid var(--vl-border); background: var(--vl-inset); }

  .st-note, .st-msg { padding: 10px 12px; border-radius: 10px; font-size: 13px; overflow-wrap: anywhere; }
  .st-note, .st-warn { background: linear-gradient(var(--vl-amber-soft), var(--vl-amber-soft)), var(--vl-surface); border: 1px solid var(--vl-amber); }
  .st-note ul { margin: 6px 0 0; padding-left: 18px; }
  .st-address { display: block; margin-top: 4px; }
  .st-address a { color: var(--vl-accent-text); text-decoration: underline; font-weight: 600; }
  .st-ok { background: linear-gradient(var(--vl-green-soft), var(--vl-green-soft)), var(--vl-surface); border: 1px solid var(--vl-green); }
  .st-err { background: linear-gradient(var(--vl-red-soft), var(--vl-red-soft)), var(--vl-surface); border: 1px solid var(--vl-red); }

  /* 16 px evita o zoom automático do iOS ao focar um campo. */
  @media (max-width: 768px) {
    .store input:not([type='checkbox']), .store select, .store textarea { font-size: 16px; }
  }
</style>
