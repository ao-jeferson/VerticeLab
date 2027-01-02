<script>
  const STACK_TONES = ['accent', 'green', 'blue', 'amber'];
  import { t, locale } from '../../lib/i18n.js';
  import { copyText } from '../../lib/clipboard.js';
  import { showToast } from '../../lib/toast.js';
  import { onDestroy, onMount, tick } from 'svelte';
  import { ArrowLeft, Copy, ExternalLink, Search, ShoppingBag } from 'lucide-svelte';
  import SelfhIcon from '../components/SelfhIcon.svelte';
  import { api, apiPost } from '../../lib/api.js';
  import { deployResult, waitDeploy } from '../../lib/deploy.js';
  import { INTEGRATED_STACKS } from '../../lib/integrated-stacks.js';
  import { installStack } from '../../lib/stack-install.js';
  import { backupChoiceToApply, catalogQuery, databaseVariable, imageUrl, installDefaults, installFromPublished, installPayload, looksSecret, missingRequired, publishTone, randomPassword, routeName, storageRoot, supportsLogin, validateInstallForm, withDatabase, withValues } from '../../lib/store-install.js';
  import { pageSize } from '../../lib/page-size.js';
  import Loading from '../../components/Loading.svelte';
  import PageSize from '../../components/PageSize.svelte';
  import InstallAdvanced from '../../components/InstallAdvanced.svelte';
  import AiInstall from '../../components/AiInstall.svelte';
  import InstallRows from '../../components/InstallRows.svelte';
  import InstallSimple from '../../components/InstallSimple.svelte';
  import AddressCheck from '../../components/AddressCheck.svelte';
  import DataWarning from '../../components/DataWarning.svelte';
  import RemoveApp from '../../components/RemoveApp.svelte';
  import AppSuggestions from '../../components/AppSuggestions.svelte';
  import Collapsible from '../../components/Collapsible.svelte';
  import { countBadge, searchForcesOpen } from '../../lib/collapse.js';
  import ComposeCheck from '../../components/ComposeCheck.svelte';
  import { apps, containers } from '../../lib/live.js';
  import { nextCopyId, readFavorites, toggleFavorite, writeFavorites } from '../../lib/favorites.js';
  import { storeApp, storePlace } from '../store.js';

  // Leva à tela do app publicado (cada layout tem a sua navegação).
  export let onOpenApps = () => {};

  let list = null, listError = '', loading = false;
  let { q, category, sort, page, anchor } = $storePlace;
  let size = pageSize('loja', 20);
  let root;
  let request = 0, timer;
  let suggestions = null; // sorteadas ao entrar na Loja; filtrar ou voltar de um app não troca

  async function load(nextPage = 1) {
    clearTimeout(timer);
    const id = ++request;
    page = nextPage;
    loading = true;
    try {
      const data = await api(catalogQuery({ q, category, sort, page, size }));
      if (id !== request) return; // uma busca mais nova já saiu
      list = data;
      storePlace.set({ q, category, sort, page, anchor });
      listError = '';
      restorePlace();
    } catch (e) {
      if (id === request) listError = $t('st.catalogUnavailable').replace('{error}', e.message);
    } finally {
      if (id === request) loading = false;
    }
  }
  function onSearch() {
    clearTimeout(timer);
    timer = setTimeout(() => load(1), 150);
  }
  function pick(cat) {
    category = cat;
    anchor = null;
    load(1);
  }
  // Guarda o cartão que serve de referência e a altura dele na tela, para voltar ao mesmo ponto.
  let placeTimer;
  function savePlace(id = '') {
    const cards = [...(root?.querySelectorAll('[data-app]') ?? [])];
    const card = cards.find((c) => c.dataset.app === id) ?? cards.find((c) => c.getBoundingClientRect().top >= 0);
    const found = card && (id || window.scrollY > 0) ? { id: card.dataset.app, top: card.getBoundingClientRect().top } : null;
    storePlace.set({ q, category, sort, page, anchor: found });
    return found;
  }
  // Salva ao parar de rolar: ao sair da Loja, a tela pode voltar ao topo antes de este componente fechar.
  function onScroll() {
    clearTimeout(placeTimer);
    placeTimer = setTimeout(() => { if (!app && !anchor) savePlace(); }, 100);
  }
  async function restorePlace() {
    if (!anchor || app) return;
    await tick();
    const card = anchor && root?.querySelector(`[data-app="${CSS.escape(anchor.id)}"]`);
    if (card) window.scrollBy(0, card.getBoundingClientRect().top - anchor.top);
  }
  // As sugestões chegam depois e empurram o catálogo: acerta de novo, se a pessoa ainda não rolou.
  $: if (suggestions) restorePlace();
  const releasePlace = () => { if (!app) anchor = null; };

  // Outros servidores do Komodo, para escolher onde o app roda. Só aparece com mais de um.
  let servers = [];
  let favoriteIds = readFavorites(); // fixados na Loja, guardados neste navegador
  let onlyFavorites = false, favoriteApps = null, favoriteError = '';
  const takenIds = (v) => (Array.isArray(v) ? v : v?.apps ?? []).map((a) => a?.id).filter(Boolean);
  let suggestionTab = 'programas'; // 'programas' ou 'stacks': duas abas de sugestões
  let stackBusy = '', stackMessage = {};
  async function runStack(stack) {
    if (stackBusy) return;
    stackBusy = stack.id;
    const say = (text) => (stackMessage = { ...stackMessage, [stack.id]: text });
    say($t('store.starting'));
    const res = await installStack(stack.apps, {
      fetch: api, post: apiPost, wait: waitDeploy, domain: list?.domain ?? '', tr: $t,
      onStep: (id, step) => say(`${id}: ${step}…`),
    });
    const names = res.done.filter((d) => d.state === 'instalado').map((d) => d.id);
    const kept = res.done.filter((d) => d.state === 'já instalado').map((d) => d.id);
    say(res.stopped
      ? $t('st.stackStopped').replace('{at}', res.at).replace('{reason}', res.stopped).replace('{names}', names.join(', ') || $t('st.stackNone'))
      : $t('st.stackReady').replace('{names}', names.join(', ') || $t('st.stackNone')).replace('{kept}', kept.length ? $t('st.stackKept').replace('{names}', kept.join(', ')) : ''));
    stackBusy = '';
  }
  let volumes = []; // volumes do servidor para instalar e guardar dados; '/' é o sistema
  onMount(() => {
    load(page);
    api('/api/hosts').then((r) => (servers = r.hosts ?? [])).catch(() => {});
    api('/api/host/volumes').then((r) => (volumes = r.volumes ?? [])).catch(() => {});
  });
  onDestroy(() => {
    clearTimeout(timer);
    clearTimeout(placeTimer);
  });

  $: categories = Object.entries(list?.counts ?? {}).filter(([name]) => name);
  $: shownApps = onlyFavorites ? (favoriteApps ?? []) : (list?.apps ?? []);
  $: copyId = app ? nextCopyId(app.id, takenIds($apps)) : '';

  function togglePin(id) {
    favoriteIds = toggleFavorite(favoriteIds, id);
    writeFavorites(favoriteIds);
    if (onlyFavorites) loadFavorites();
  }

  async function loadFavorites() {
    favoriteError = '';
    try {
      const data = await api('/api/catalog?per_page=0');
      favoriteApps = data.apps.filter((a) => favoriteIds.includes(a.id));
    } catch {
      favoriteApps = [];
      favoriteError = $t('store.favoritesError');
    }
  }

  function toggleOnlyFavorites() {
    onlyFavorites = !onlyFavorites;
    if (onlyFavorites) loadFavorites();
  }

  // Cópia de um app já instalado: o formulário passa a ser de um app novo, com outro nome.
  function installCopy() {
    app = { ...app, id: copyId, installed: false };
    form = installDefaults(app);
    tab = 'form'; yaml = ''; check = null; compose = ''; previewed = ''; published = false;
    removed = ''; installed = false; result = null; error = '';
    advancedOpen = false; fieldErrors = {}; backupInitial = 'off'; backupTouched = false; backupKnown = false; backupNote = '';
  }

  // Instalação: gera o compose, mostra, e só envia ao Git com um segundo clique.
  let app = null, detail = null, form = null;
  let unsaved = null, removed = '', installed = false;
  let dataWarning = null, risks = [], check = null, reading = false, published = false;
  let tab = 'form', yaml = '', formEl, editor;
  let yamlOpen = false;
  // Erro ou edição à mão abrem o YAML sozinhos; sem isso, ele fica minimizado.
  $: if (check?.errors.length || edited) yamlOpen = true;
  let compose = '', previewed = '', busy = '', error = '', result = null, copied = false;
  let advancedOpen = false, fieldErrors = {};
  // Backup diário do instalar simples: agenda atual lida ao abrir, para só
  // aplicar depois de publicar o que a pessoa escolheu (ver backupChoiceToApply).
  let backupInitial = 'off', backupTouched = false, backupKnown = false, backupNote = '';
  // Editado à mão: o arquivo da aba YAML vale no lugar do que o formulário geraria.
  $: edited = !!compose && yaml !== compose;
  // As confirmações não mudam o compose: ficam fora da comparação com a revisão.
  // Opção do volume; se o valor atual sumiu da lista (volume desmontado), ele continua para não trocar sem aviso.
  const volumeOptions = (list, current) => {
    const base = [{ mount: '/', label: $t('st.volumeSystem') }, ...list.filter((v) => v.mount !== '/').map((v) => ({ mount: v.mount, label: `${v.mount} (${v.fs}${v.read_only ? $t('st.readOnlySuffix') : ''})` }))];
    return current && !base.some((v) => v.mount === current) ? [...base, { mount: current, label: `${current}${$t('st.unavailableSuffix')}` }] : base;
  };
  $: payloadKey = app && form ? JSON.stringify(installPayload(app, { ...form, accept_data_loss: false, accept_risks: false, accept_image: false }, edited ? yaml : null, list?.domain ?? '')) : '';
  $: ready = !!compose && payloadKey === previewed && !check?.errors.length;
  $: missingImages = (check?.images ?? []).filter((i) => i.state === 'missing');
  // Instalação só por IP: sem subdomínio nem rota, cada app recebe uma porta do servidor.
  $: byIp = list?.domain === '';
  // O Authelia nunca bloqueia a instalação: sem ele ligado, o app sai sem o login dele, e o servidor avisa.
  $: noAuthelia = !byIp && list?.authelia === false;
  $: if (byIp && form && form.auth_mode !== 'public') form.auth_mode = 'public';
  // Com domínio, o container no ar não basta: o endereço pode levar a outro servidor.
  $: checksAddress = installed && !byIp && !!result?.url?.startsWith('https://');
  $: host = form ? `${routeName(form.subdomain, list?.domain ?? '') || app.id}.${list?.domain ?? $t('st.yourDomain')}` : '';

  function open(item) {
    if (!app && root) anchor = savePlace(item.id);
    app = item;
    form = installDefaults(item);
    tab = 'form'; yaml = ''; check = null; published = false; removed = ''; installed = false; readUnsaved(item);
    detail = null; dataWarning = null; risks = []; reading = true; compose = ''; previewed = ''; busy = ''; error = ''; result = null; copied = false;
    advancedOpen = false; fieldErrors = {}; backupInitial = 'off'; backupTouched = false; backupKnown = false; backupNote = '';
    // Agenda de backup que o app já tem: o campo abre nela, sem inventar.
    api(`/api/app-backups/apps/${encodeURIComponent(item.id)}`)
      .then((r) => {
        if (app !== item) return;
        backupInitial = r.frequency ?? 'off';
        backupKnown = true;
        if (backupTouched) return;
        form = { ...form, backup_daily: backupInitial !== 'off' };
      })
      .catch(() => {
        // Sem leitura: app instalado mantém o que a tela mostra; só vale se mexer.
        if (app === item && item.installed) backupInitial = form.backup_daily ? 'daily' : 'off';
      });
    window.scrollTo({ top: 0 });
    api(`/api/catalog/${encodeURIComponent(item.id)}`)
      .then((d) => { if (app === item) detail = d; })
      .catch(() => { if (app === item) detail = {}; });
    // Publicado antes: abre com as escolhas que estão no Git, para não perder nenhuma ao publicar de novo.
    api(`/api/apps/${encodeURIComponent(item.id)}/options`)
      .then((r) => { if (app === item && r.current) { form = { ...installFromPublished(item, r.current), backup_daily: backupTouched ? form.backup_daily : backupKnown ? backupInitial !== 'off' : true }; published = true; } })
      .catch((e) => { if (app === item) error = $t('st.readInstallFail').replace('{error}', e.message); })
      .finally(() => { if (app === item) reading = false; });
  }
  // Escolhido no Início ou na busca, também com a Loja já aberta.
  $: if ($storeApp) { open($storeApp); storeApp.set(null); }
  function close() {
    app = null;
    form = null;
    restorePlace();
    load(page); // atualiza o selo Instalado, na mesma página
  }

  // Pastas com dados só dentro do container: a desinstalação avisa antes.
  async function readUnsaved(item) {
    unsaved = null;
    const d = await api(`/api/apps/${encodeURIComponent(item.id)}/gitops`).catch(() => null);
    if (app === item) unsaved = d?.data_warning?.folders ?? null;
  }
  // Desinstalado: a página volta a oferecer uma instalação nova.
  function onRemoved(r) {
    app.installed = false;
    open(app);
    removed = r.message;
    apps.refresh();
    containers.refresh();
  }

  // Gera o arquivo pelo formulário, ou confere o que foi editado à mão, e mostra na aba YAML.
  async function preview() {
    const item = app, manual = edited;
    if (!manual) {
      const invalid = validateInstallForm(item, form, { domain: list?.domain ?? '', byIp });
      const errKeys = { subdomainInvalid: 'st.simple.errSubdomain', hostPortInvalid: 'st.simple.errHostPort', imageEmpty: 'st.simple.errImageEmpty', imageSpaces: 'st.simple.errImageSpaces', portInvalid: 'st.simple.errPort' };
      fieldErrors = Object.fromEntries(invalid.map((e) => [e.field, $t(errKeys[e.code])]));
      if (invalid.length) {
        if (invalid.some((e) => e.field === 'image' || e.field === 'port')) advancedOpen = true;
        error = invalid.map((e) => fieldErrors[e.field]).join(' ');
        tab = 'form';
        await tick();
        formEl?.querySelector(`[data-field="${invalid[0].field}"]`)?.focus();
        return;
      }
      const missing = missingRequired(item, form, published);
      if (missing.length) {
        advancedOpen = true; // as variáveis moram no avançado
        error = $t('st.fillRequired').replace('{fields}', missing.join(', '));
        tab = 'form';
        return;
      }
    }
    const key = payloadKey;
    busy = 'preview'; error = ''; result = null; copied = false;
    try {
      const r = await apiPost('/api/publish/preview', JSON.parse(key));
      if (app !== item) return;
      if (!manual) compose = yaml = r.compose;
      dataWarning = r.data_warning;
      risks = r.risks ?? [];
      check = { errors: r.errors ?? [], warnings: r.warnings ?? [], images: r.images ?? [], variables: r.variables ?? [] };
      answers = Object.fromEntries(check.variables.map((v) => [v.name, '']));
      form.accept_risks = form.accept_image = form.accept_data_loss = false;
      previewed = key;
      tab = 'yaml';
    } catch (e) {
      if (app === item) error = e.message;
    } finally {
      if (app === item) busy = '';
    }
  }

  // Valores que o arquivo exige e ninguém informou ainda: guarda e confere de novo.
  let answers = {};
  async function fillVariables() {
    form.options.env = withValues(form.options.env, answers);
    await tick();
    preview();
  }

  function openYaml() {
    if (busy || tab === 'yaml') return;
    if (edited || result || payloadKey === previewed) tab = 'yaml';
    else preview(); // valida com mensagem clara e só troca de aba se passar
  }
  function discard() {
    yaml = compose = previewed = '';
    check = null; error = ''; tab = 'form';
  }
  async function goToLine(line) {
    yamlOpen = true;
    await tick();
    const start = yaml.split('\n').slice(0, line - 1).join('\n').length + (line > 1 ? 1 : 0);
    const end = yaml.indexOf('\n', start);
    editor.focus();
    editor.setSelectionRange(start, end < 0 ? yaml.length : end);
    editor.scrollTop = (line - 4) * parseFloat(getComputedStyle(editor).lineHeight);
  }
  function moveTab(e) {
    if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
    if (tab === 'form') openYaml(); else tab = 'form';
  }

  async function publish() {
    if (!ready || busy) return;
    const item = app;
    busy = 'publish'; error = '';
    try {
      const r = await apiPost('/api/publish', { ...JSON.parse(previewed), accept_data_loss: form.accept_data_loss, accept_risks: form.accept_risks, accept_image: form.accept_image });
      const backupFrequency = backupChoiceToApply({ daily: form.backup_daily, initialFrequency: backupInitial, touched: backupTouched });
      if (backupFrequency) {
        try {
          await apiPost(`/api/app-backups/apps/${encodeURIComponent(item.id)}`, { frequency: backupFrequency }, 'PUT');
          backupInitial = backupFrequency;
          backupNote = $t(backupFrequency === 'daily' ? 'st.simple.backupApplied' : 'st.simple.backupAppliedOff');
        } catch { backupNote = $t('st.simple.backupApplyFailed'); }
      }
      suggestions = suggestions?.filter((a) => a.id !== item.id) ?? null;
      if (app !== item) return;
      // O Komodo instala em segundo plano: só é sucesso quando ele termina sem erro.
      if (r.update_id) {
        busy = 'install';
        const deploy = await waitDeploy(r.update_id, () => app === item);
        if (app !== item) return;
        const done = deployResult(r, deploy, app.name, $t);
        // Na falha o formulário continua aberto, para corrigir e publicar de novo.
        if (done.failed) error = done.message;
        else { result = done; installed = deploy.state === 'ok'; }
      } else result = r;
      published = true; // já está no Git, mesmo se a instalação falhou
      readUnsaved(item);
    } catch (e) {
      if (app === item) error = e.message;
    } finally {
      if (app === item) busy = '';
    }
  }

  async function copy() {
    copied = await copyText(yaml);
    if (copied) showToast($t('toast.copied'));
    else { error = $t('store.copyError'); showToast($t('toast.copyFailed'), 'error'); }
  }
</script>

<svelte:window on:scroll|passive={onScroll} on:wheel|passive={releasePlace} on:pointerdown={releasePlace} on:touchmove|passive={releasePlace} on:keydown={releasePlace} />

<section class="store" bind:this={root}>
  {#if app}
    <div>
      <button class="vl-btn vl-btn-sm" type="button" disabled={busy === 'publish'} on:click={close}><ArrowLeft size={14} /> {$t('store.backToStore')}</button>
    </div>

    <div class="st-panel vl-glass">
      <div class="st-app-head">
        <SelfhIcon slug={app.id} url={app.icon} size={44} alt="" />
        <div>
          <h1>{app.name}</h1>
          <p class="st-muted">{app.category} · {app.id}</p>
        </div>
      </div>
      <p class="st-desc">{#if detail?.description}{detail.description}{:else if detail?.summary}<span lang="en">{detail.summary}</span>{:else if detail}{$t('st.noDescription')}{:else}<Loading inline text={$t('store.loadingDetails')} />{/if}</p>
      {#if detail}
        <dl class="st-facts">
          <div><dt>{$t('store.image')}</dt><dd><code>{app.image}</code></dd></div>
          {#if detail.version}<div><dt>{$t('store.currentVersion')}</dt><dd>{detail.version}</dd></div>{/if}
          <div><dt>{$t('store.innerPort')}</dt><dd>{app.port}</dd></div>
          <div><dt>{$t('store.dataIn')}</dt><dd>{!detail.volumes_known ? $t('st.volumesUnknown') : app.volumes?.length ? app.volumes.join(', ') : $t('st.noDataStored')}</dd></div>
        </dl>
        <div class="st-links">
          <a href="https://selfh.st/apps/" target="_blank" rel="noopener">{$t('store.searchSelfhst')} <ExternalLink size={13} /></a>
          {#if imageUrl(app.image)}<a href={imageUrl(app.image)} target="_blank" rel="noopener">{$t('store.imagePage')} <ExternalLink size={13} /></a>{/if}
          {#if detail.compose_url}<a href={detail.compose_url} target="_blank" rel="noopener">{$t('store.composeCatalog')} <ExternalLink size={13} /></a>{/if}
        </div>
      {/if}
      {#if detail?.origin === 'automatico'}
        <p class="st-note">{app.defaults?.note}</p>
      {:else if detail && !detail.description}
        <p class="st-note">{$t('store.untested')}</p>
      {/if}
      {#if app.defaults?.note && detail?.origin !== 'automatico'}<p class="st-muted">{app.defaults.note}</p>{/if}
      {#if detail?.needs?.length}
        <p class="st-note"><strong>{$t('st.needsApp').replace('{needs}', detail.needs.join($t('st.and')))}</strong> {detail.needs.includes($t('store.postgres')) ? $t('st.needsPostgres') : ''}{$t('st.needsVars')}</p>
      {/if}
      {#if app.installed}
        <div class="st-actions"><button class="vl-btn vl-btn-sm" type="button" on:click={installCopy}>{$t('st.installCopy').replace('{id}', copyId)}</button></div>
        <p class="st-note">{$t('st.alreadyInstalled')}{#if !published && !reading}{$t('st.uninstallNeedsPublish')}{/if}</p>
      {/if}
    </div>

    {#if removed}<p class="st-msg st-ok" role="status">{removed}</p>{/if}
    {#if published && !reading}
      {#key app.id}<RemoveApp name={app.id} verb="uninstall" {unsaved} {onRemoved} busyElsewhere={!!busy} />{/key}
    {/if}

    <!-- svelte-ignore a11y-interactive-supports-focus -->
    <div class="vl-tabs" role="tablist" aria-label={$t('store.installConfig')} on:keydown={moveTab}>
      <button type="button" role="tab" id="st-tab-form" aria-controls="st-form" aria-selected={tab === 'form'} on:click={() => (tab = 'form')}>{$t('store.form')}</button>
      <button type="button" role="tab" id="st-tab-yaml" aria-controls="st-yaml" aria-selected={tab === 'yaml'} disabled={reading} on:click={openYaml}>YAML{edited ? $t('st.yamlEditedSuffix') : ''}</button>
    </div>

    <div id="st-form" role="tabpanel" hidden={tab !== 'form'} aria-labelledby="st-tab-form">
    <form class="st-panel vl-glass" bind:this={formEl} on:submit|preventDefault={preview} on:input={(e) => { const f = e.target.dataset?.field; if (f && fieldErrors[f]) fieldErrors = { ...fieldErrors, [f]: undefined }; }} aria-label={`${$t('store.install')} ${app.name}`}>
      <h2>{$t('store.install')}</h2>
      {#if edited}
        <div class="st-note">{$t('store.yamlEdited')} <button class="vl-btn vl-btn-sm" type="button" disabled={!!busy || !!result} on:click={discard}>{$t('store.discardEdit')}</button></div>
      {/if}
      <fieldset disabled={!!busy || !!result || reading || edited}>
        <InstallSimple {app} bind:form domain={list?.domain ?? ''} {byIp} {noAuthelia} {host} errors={fieldErrors} onBackupTouch={() => (backupTouched = true)} />
        <details class="st-advanced" open={advancedOpen} on:toggle={(e) => (advancedOpen = e.currentTarget.open)}>
          <summary>{$t('st.simple.advanced')}</summary>
          <div class="st-advanced-body">
        <div class="st-fields">
          <label>{$t('store.dockerImage')}<input class="vl-input" data-field="image" aria-invalid={!!fieldErrors.image} bind:value={form.image} />{#if fieldErrors.image}<small class="st-field-err" role="alert">{fieldErrors.image}</small>{/if}</label>
          <label>{$t('store.innerPort')}<input class="vl-input" data-field="port" aria-invalid={!!fieldErrors.port} type="number" min="1" max="65535" bind:value={form.port} />{#if fieldErrors.port}<small class="st-field-err" role="alert">{fieldErrors.port}</small>{/if}</label>
          {#if servers.length > 1}
          <label>{$t('st.server')}
            <select class="vl-select" bind:value={form.server}>
              {#each servers as s (s.id)}<option value={s.local ? '' : s.name}>{s.name}{s.local ? $t('st.thisHostSuffix') : ''}</option>{/each}
            </select>
          </label>
          {/if}
          {#if !byIp}
          {#if supportsLogin(app.id)}
          <label>{$t('st.appLogin')}
            <select class="vl-select" bind:value={form.options.login_mode}>
              <option value="panel">{$t('st.loginPanel')}</option>
              <option value="own">{$t('st.loginOwn')}</option>
            </select>
          </label>
          {#if form.options.login_mode === 'panel'}
          <label>{$t('st.panelPassword')}
            <input class="vl-input" type="password" autocomplete="new-password" bind:value={form.login_password} />
          </label>
          <small class="st-muted">{$t('st.panelPasswordHint')}</small>
          {/if}
          {/if}
          {/if}
        </div>
        {#if !byIp}<label class="st-check"><input type="checkbox" bind:checked={form.rate_limit} /> {$t('store.rateLimit')}</label>{/if}
        <label class="st-check"><input type="checkbox" bind:checked={form.with_postgres} disabled={!!app.defaults?.with_postgres} on:change={() => (form.options.env = withDatabase(app.id, form.options.env, form.with_postgres))} /> {app.defaults?.with_postgres ? $t('store.postgresRequired') : $t('store.includePostgres')}</label>
        {#if app.defaults?.with_redis}<label class="st-check"><input type="checkbox" bind:checked={form.with_redis} disabled /> {$t('store.redisRequired')}</label>{/if}
        {#if app.defaults?.note}<p class="st-muted">{app.defaults.note}</p>{/if}
        <AiInstall ai={app.ai} bind:form={form.ai} published={published} />
        {#if form.with_postgres}
          <p class="st-muted">{$t('st.dbPasswordHelpBefore')}<code>{databaseVariable(app.id)}</code>{$t('st.dbPasswordHelpMiddle')}<code>{app.id}-db</code>{$t('st.dbPasswordHelpAfter')}<code>{app.id}</code>{$t('st.dbPasswordHelpEnd')}</p>
        {/if}
        <div class="st-fields">
          <label>{$t('st.installVolume')}
            <select class="vl-select" bind:value={form.install_volume} on:change={() => (form.data_volume = form.install_volume)}>
              {#each volumeOptions(volumes, form.install_volume) as v (v.mount)}<option value={v.mount}>{v.label}</option>{/each}
            </select>
          </label>
          <label>{$t('st.dataVolume')}
            <select class="vl-select" bind:value={form.data_volume}>
              {#each volumeOptions(volumes, form.data_volume) as v (v.mount)}<option value={v.mount}>{v.label}</option>{/each}
            </select>
          </label>
        </div>
        <label>{$t('st.dataFolders')}
          <textarea class="vl-input st-code" rows="2" bind:value={form.volumes}></textarea>
        </label>
        <p class="st-muted">{$t('st.dataFoldersHelpBefore')}<code>{storageRoot(form.data_volume)}/{app.id}</code>.</p>
        {#if form.data_volume && form.data_volume !== '/'}
          <p class="st-msg st-warn" role="note">{$t('st.dataOutsideWarn')}</p>
        {/if}
        <InstallRows title={$t('store.variables')} hint={$t('st.variablesHint').replace('{password}', $t('store.password'))} add={$t('st.addVariable')} blank={{ name: '', value: '', secret: false }} bind:rows={form.options.env} let:i>
          <input class="vl-input st-code" placeholder={$t('store.nameCaps')} aria-label={$t('store.varName')} autocapitalize="none" spellcheck="false" bind:value={form.options.env[i].name} />
          {#if form.options.env[i].secret}
            <input class="vl-input st-code" type="password" placeholder={$t('store.password')} aria-label={$t('store.varValue')} autocomplete="new-password" bind:value={form.options.env[i].value} />
          {:else}
            <input class="vl-input st-code" placeholder={$t('store.valueLower')} aria-label={$t('store.varValue')} autocapitalize="none" spellcheck="false" bind:value={form.options.env[i].value} />
          {/if}
          <label><input type="checkbox" bind:checked={form.options.env[i].secret} /> {$t('store.password')}</label>
        </InstallRows>
        <InstallAdvanced bind:options={form.options} port={form.port} hasDomain={!byIp} needsSocket={!!app.defaults?.docker_socket} />
          </div>
        </details>
        <div>
          <button class="vl-btn" class:vl-btn-primary={!edited} type="submit">{#if busy === 'preview'}<Loading inline text={$t('store.generating')} />{:else}{$t('st.reviewInstall')}{/if}</button>
        </div>
      </fieldset>
      {#if error}<p class="st-msg st-err" role="alert">{error}</p>{/if}
    </form>
    </div>

    {#if tab === 'yaml'}
      <div class="st-panel vl-glass" id="st-yaml" role="tabpanel" aria-labelledby="st-tab-yaml">
        <!-- Minimizado por padrão: abre sozinho só com erro ou edição, ou quando a pessoa abre. -->
        <details class="st-yaml-box" open={yamlOpen} on:toggle={(e) => (yamlOpen = e.currentTarget.open)}>
          <summary>docker-compose.yml{check?.errors.length ? $t('st.composeErrorsSuffix') : ''}</summary>
          <div class="st-row">
            <p class="st-muted">{$t('store.yamlWarn')}</p>
            <div class="st-actions">
              {#if edited && !result}<button class="vl-btn vl-btn-sm" type="button" disabled={!!busy} on:click={discard}>{$t('store.discardEdit')}</button>{/if}
              <button class="vl-btn vl-btn-sm" type="button" on:click={copy}><Copy size={14} /> {copied ? $t('common.copied') : $t('common.copy')}</button>
            </div>
          </div>
          <textarea class="vl-input st-code st-yaml" rows="20" wrap="off" spellcheck="false" autocapitalize="none" aria-label={$t('store.composeContent')} readonly={!!busy || !!result} bind:this={editor} bind:value={yaml}></textarea>
        </details>
        {#if check && payloadKey === previewed && !result}<ComposeCheck {check} onLine={goToLine} />{/if}
        {#if check?.variables.length && payloadKey === previewed && !result}
          <form class="st-vars" on:submit|preventDefault={fillVariables}>
            <h2>{$t('store.varsRequested')}</h2>
            <p class="st-muted">{$t('store.valuesKomodo')}</p>
            {#each check.variables as v (v.name)}
              <label>{v.name}{v.required ? '' : $t('st.varOptionalSuffix')}
                <span class="st-var">
                  {#if looksSecret(v.name)}
                    <input class="vl-input st-code" type="password" autocomplete="new-password" required={v.required} bind:value={answers[v.name]} />
                    <button class="vl-btn vl-btn-sm" type="button" on:click={() => (answers[v.name] = randomPassword())}>{answers[v.name] ? $t('store.generateAnother') : $t('store.generatePassword')}</button>
                  {:else}
                    <input class="vl-input st-code" autocapitalize="none" spellcheck="false" required={v.required} bind:value={answers[v.name]} />
                  {/if}
                </span>
              </label>
            {/each}
            <div><button class="vl-btn vl-btn-primary" type="submit" disabled={!!busy || !Object.values(answers).some(Boolean)}>{#if busy === 'preview'}<Loading inline text={$t('store.validating')} />{:else}{$t('st.useValues')}{/if}</button></div>
          </form>
        {/if}
        {#if error}<p class="st-msg st-err" role="alert">{error}</p>{/if}
        {#if backupNote}<p class="st-msg {backupNote === $t('st.simple.backupApplyFailed') ? 'st-warn' : 'st-ok'}" role="status">{backupNote}</p>{/if}
        {#if result}
          <p class="st-msg {publishTone(result) === 'warn' ? 'st-warn' : 'st-ok'}" role="status">
            {result.message}
            {#if result.url && !checksAddress}<span class="st-address">{$t('store.addressLabel')} <a href={result.url} target="_blank" rel="noopener">{result.url}</a></span>{/if}
          </p>
          {#if checksAddress}<AddressCheck name={app.id} url={result.url} auto patience={30000} />{/if}
          <div class="st-actions">
            <button class="vl-btn vl-btn-primary" type="button" on:click={() => onOpenApps(app.id)}>{$t('store.seeInApps')}</button>
            <button class="vl-btn" type="button" on:click={close}>{$t('store.backToStore')}</button>
          </div>
        {:else if ready}
          {#if dataWarning}
            <DataWarning name={app.id} warning={dataWarning} />
            <label class="st-check"><input type="checkbox" bind:checked={form.accept_data_loss} /> {$t('store.copiedData')}</label>
          {/if}
          {#if missingImages.length}
            <label class="st-check"><input type="checkbox" bind:checked={form.accept_image} /> {$t('store.privateImage')}</label>
          {/if}
          {#if risks.length}
            <div class="st-note" role="alert">
              <strong>{$t('store.serverAccess')}</strong>
              <ul>{#each risks as risk}<li>{risk}</li>{/each}</ul>
            </div>
            <label class="st-check"><input type="checkbox" bind:checked={form.accept_risks} /> {$t('store.trustApp')}</label>
          {/if}
          <p class="st-muted">{$t('store.publishHelp')}</p>
          <div>
            <button class="vl-btn vl-btn-primary" type="button" disabled={!!busy || (!!dataWarning && !form.accept_data_loss) || (risks.length > 0 && !form.accept_risks) || (missingImages.length > 0 && !form.accept_image)} on:click={publish}>{#if busy === 'publish'}<Loading inline text={$t('store.publishing')} />{:else if busy === 'install'}<Loading inline text={$t('store.installing')} />{:else}{$t('st.publishApp').replace('{name}', app.name)}{/if}</button>
          </div>
        {:else}
          <p class="st-muted">{check?.errors.length && payloadKey === previewed ? $t('store.fixFile') : $t('store.fileChanged')}</p>
          <div>
            <button class="vl-btn vl-btn-primary" type="button" disabled={!!busy} on:click={preview}>{#if busy === 'preview'}<Loading inline text={$t('store.validating')} />{:else}{$t('st.validateYaml')}{/if}</button>
          </div>
        {/if}
      </div>
    {/if}
  {:else}
    <div>
      <h1>{$t('store.title')}</h1>
      <p class="st-muted">{$t('store.intro')}</p>
    </div>

    <label class="st-search">
      <Search size={16} />
      <input class="vl-input" type="search" placeholder={$t('store.searchPlaceholder')} aria-label={$t('store.searchLabel')} bind:value={q} on:input={onSearch} />
    </label>

    <label class="st-sort">{$t('st.sortBy')}
      <select class="vl-select" bind:value={sort} on:change={() => { anchor = null; load(1); }}>
        <option value="">{$t('store.highlights')}</option>
        <option value="az">{$t('store.sortAz')}</option>
        <option value="za">{$t('store.sortZa')}</option>
      </select>
    </label>
    <PageSize list="loja" bind:value={size} onChange={() => { anchor = null; load(1); }} />

    <div class="st-chips" role="group" aria-label={$t('store.favorites')}>
      <button type="button" class:active={onlyFavorites} aria-pressed={onlyFavorites} on:click={toggleOnlyFavorites}>★ {$t('store.favorites')} ({favoriteIds.length.toLocaleString($locale)})</button>
    </div>
    {#if favoriteError}<div class="st-msg st-err" role="alert">{favoriteError}</div>{/if}

    {#if categories.length}
      <details class="st-filters">
      <summary>{$t('st.filterCategory').replace('{category}', category || $t('st.allCategories'))}</summary>
      <div class="st-chips" role="group" aria-label={$t('store.categories')}>
        <button type="button" class:active={category === ''} aria-pressed={category === ''} on:click={() => pick('')}>{$t('st.allCategories')} ({list.counts[''].toLocaleString($locale)})</button>
        {#each categories as [name, count]}
          <button type="button" class:active={category === name} aria-pressed={category === name} on:click={() => pick(name)}>{name} ({count.toLocaleString($locale)})</button>
        {/each}
      </div>
      </details>
    {/if}


    {#if listError}
      <div class="st-msg st-err" role="alert">{listError} <button class="vl-btn vl-btn-sm" type="button" on:click={() => load(page)}>{$t('common.retry')}</button></div>
    {/if}
    {#if loading && !list}<Loading text={$t('store.loadingCatalog')} />{:else}<p class="st-muted" aria-live="polite">{#if loading}<Loading inline text={$t('store.loadingCatalog')} />{:else}{list ? $t(list.total === 1 ? 'st.appsCountOne' : 'st.appsCount').replace('{count}', list.total.toLocaleString($locale)) : ''}{/if}</p>{/if}

    <Collapsible id="loja-catalogo" title={$t('store.catalog')} badge={list ? countBadge(shownApps.length, list.total) : ''} forceOpen={searchForcesOpen(q) || !!category || onlyFavorites}>
    {#if shownApps.length}
      <div class="st-grid">
        {#each shownApps as item (item.id)}
          <div class="st-cell vl-glass">
            <button class="st-card" type="button" data-app={item.id} on:click={() => open(item)}>
              <SelfhIcon slug={item.id} url={item.icon} size={34} alt="" name={item.name} />
              <span class="st-card-text">
                <strong>{item.name}</strong>
                <span class="st-muted">{item.category}</span>
                {#if item.description}<span class="st-card-desc">{item.description}</span>{/if}
              </span>
              {#if item.installed}<span class="vl-badge vl-badge-green">{$t('store.installed')}</span>{/if}
            </button>
            <button class="st-pin" type="button" aria-pressed={favoriteIds.includes(item.id)} aria-label={`${favoriteIds.includes(item.id) ? $t('store.unpin') : $t('store.pin')} ${item.name}`} on:click={() => togglePin(item.id)}>{favoriteIds.includes(item.id) ? '★' : '☆'}</button>
          </div>
        {/each}
      </div>
      {#if !onlyFavorites && list}
      <nav class="st-pager" aria-label={$t('store.pages')}>
        <button class="vl-btn vl-btn-sm" type="button" disabled={page <= 1 || loading} on:click={() => load(page - 1)}>{$t('common.previous')}</button>
        <span class="st-muted">{$t('st.pageOf').replace('{page}', list.page.toLocaleString($locale)).replace('{total}', list.total_pages.toLocaleString($locale))}</span>
        <button class="vl-btn vl-btn-sm" type="button" disabled={page >= list.total_pages || loading} on:click={() => load(page + 1)}>{$t('common.next')}</button>
      </nav>
      {/if}
    {#if !onlyFavorites && list}
    {#if !q && !category && !sort && page === 1}
      <div class="st-chips" role="tablist" aria-label={$t('store.suggestions')}>
        <button type="button" role="tab" aria-selected={suggestionTab === 'programas'} class:active={suggestionTab === 'programas'} on:click={() => (suggestionTab = 'programas')}>{$t('store.programs')}</button>
        <button type="button" role="tab" aria-selected={suggestionTab === 'stacks'} class:active={suggestionTab === 'stacks'} on:click={() => (suggestionTab = 'stacks')}>{$t('store.stacks')}</button>
      </div>
      {#if suggestionTab === 'programas'}
        <AppSuggestions bind:apps={suggestions} onPick={open} />
      {:else}
        <div class="st-stacks">
          {#each INTEGRATED_STACKS as stack, i (stack.id)}
            <article class="st-panel vl-glass st-stack tone-{STACK_TONES[i % STACK_TONES.length]}">
              <div class="st-stack-icons" aria-hidden="true">
                {#each stack.apps as slug (slug)}<span class="st-stack-icon"><SelfhIcon {slug} size={28} alt="" /></span>{/each}
              </div>
              <h3>{$t(stack.nameKey)}</h3>
              <p class="st-muted">{$t(stack.summaryKey)}</p>
              <p><strong>{$t('store.appsLabel')}</strong> {stack.apps.join(', ')}</p>
              <p class="st-muted"><strong>{$t('store.originLabel')}</strong>
                {#each stack.sources as src, i}{#if i}, {/if}<a href={src.url} target="_blank" rel="noopener">{src.labelKey ? $t(src.labelKey) : src.label}</a>{/each}
              </p>
              <div class="st-actions">
                <button class="vl-btn vl-btn-primary vl-btn-sm" type="button" disabled={!!stackBusy} on:click={() => runStack(stack)}>{stackBusy === stack.id ? $t('store.installing') : $t('store.installStack')}</button>
              </div>
              {#if stackMessage[stack.id]}<p class="st-msg st-ok" role="status">{stackMessage[stack.id]}</p>{/if}
            </article>
          {/each}
        </div>
      {/if}
    {/if}
    {/if}
    {:else if list && !loading}
      <div class="st-panel vl-glass st-empty"><ShoppingBag size={22} /> {$t('store.noMatch')}</div>
    {/if}
    </Collapsible>
  {/if}
</section>

<style>
  .store { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
  h1 { margin: 0; font-size: 24px; }
  h2 { margin: 0; font-size: 16px; }
  p { margin: 0; }
  .st-muted { font-size: 13px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .st-desc { font-size: 14px; }

  .st-search { position: relative; display: block; color: var(--vl-text-muted); }
  .st-search :global(svg) { position: absolute; left: 12px; top: 50%; transform: translateY(-50%); z-index: 1; }
  .st-search input { padding-left: 36px; background: var(--vl-surface-solid); }

  .st-stack { border-top: 3px solid var(--tone); background: linear-gradient(var(--tone-soft), var(--tone-soft)), var(--vl-surface); min-width: 0; }
  .st-stack.tone-accent { --tone: var(--vl-accent); --tone-soft: var(--vl-accent-soft); }
  .st-stack.tone-green { --tone: var(--vl-green); --tone-soft: var(--vl-green-soft); }
  .st-stack.tone-blue { --tone: var(--vl-blue); --tone-soft: var(--vl-blue-soft); }
  .st-stack.tone-amber { --tone: var(--vl-amber); --tone-soft: var(--vl-amber-soft); }
  .st-stack-icons { display: flex; flex-wrap: wrap; gap: 8px; }
  .st-stack-icon { display: grid; place-items: center; width: 42px; height: 42px; border-radius: 10px; background: var(--vl-inset); border: 1px solid var(--vl-border); }
  .st-stacks { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); }
  .st-cell { position: relative; display: flex; align-items: stretch; border-radius: 10px; min-width: 0; overflow: hidden; }
  .st-cell:hover { background: var(--vl-surface-hover); border-color: var(--vl-accent); }
  .st-pin { flex: none; align-self: stretch; width: 44px; display: grid; place-items: center; background: none; border: 0; border-left: 1px solid var(--vl-border); font-size: 18px; line-height: 1; cursor: pointer; color: var(--vl-text-muted); }
  .st-pin:hover, .st-pin:focus-visible { color: var(--vl-amber); }
  .st-pin[aria-pressed='true'] { color: var(--vl-amber); }
  .st-sort { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--vl-text-muted); }
  .st-sort select { width: auto; }
  .st-facts { margin: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); gap: 10px; font-size: 13px; }
  .st-facts dt { font-size: 12px; color: var(--vl-text-muted); }
  .st-facts dd { margin: 0; overflow-wrap: anywhere; }
  .st-links { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 13px; }
  .st-links a { display: inline-flex; align-items: center; gap: 5px; color: var(--vl-accent-text); text-decoration: underline; }
  .st-yaml { white-space: pre; overflow: auto; line-height: 1.5; resize: vertical; }
  .st-yaml-box > summary { cursor: pointer; font-weight: 600; margin: 4px 0 10px; }
  [hidden] { display: none; }

  .st-chips { display: flex; flex-wrap: wrap; gap: 6px; }
  .st-chips button {
    padding: 6px 12px; border-radius: 999px; font-size: 12px; cursor: pointer; white-space: nowrap;
    border: 1px solid var(--vl-border-strong); background: var(--vl-surface); color: var(--vl-text);
  }
  .st-chips button.active { background: var(--vl-accent); border-color: transparent; color: var(--vl-on-accent); }

  .st-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 260px), 1fr)); gap: 12px; }
  .st-card {
    flex: 1; display: flex; align-items: center; gap: 12px; padding: 14px; border: 0; background: none;
    color: var(--vl-text); text-align: left; cursor: pointer; min-width: 0; font: inherit;
  }
  .st-card-text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .st-card :global(.vl-badge) { flex: none; }
  .st-card-desc {
    font-size: 12px; color: var(--vl-text-muted); line-height: 1.35;
    display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  }
  .st-card-text strong { font-size: 14px; overflow-wrap: break-word; word-break: normal; }
  .st-card { flex-wrap: wrap; }
  .st-card-text { flex: 1 1 140px; }
  .st-card > .vl-badge { flex: none; }
  .st-filters summary { cursor: pointer; font-size: 13px; color: var(--vl-text-muted); padding: 6px 0; }

  .st-pager { display: flex; align-items: center; justify-content: center; gap: 12px; }
  .vl-btn:disabled { opacity: 0.5; cursor: not-allowed; }

  .st-panel { padding: 16px; border-radius: 10px; display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .st-empty { align-items: center; color: var(--vl-text-muted); }
  .st-app-head { display: flex; align-items: center; gap: 14px; }
  .st-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .st-actions { display: flex; flex-wrap: wrap; gap: 8px; }

  fieldset { border: 0; margin: 0; padding: 0; min-width: 0; display: flex; flex-direction: column; gap: 12px; }
  .st-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; }
  form label { display: flex; flex-direction: column; gap: 5px; font-size: 13px; }
  .st-panel label.st-check { flex-direction: row; align-items: center; gap: 8px; font-size: 14px; }
  .st-vars { display: flex; flex-direction: column; gap: 12px; }
  .st-var { display: flex; align-items: center; gap: 8px; }
  .st-var .vl-input { flex: 1; min-width: 0; }
  .st-code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
  .st-advanced { border: 1px dashed var(--vl-border-strong); border-radius: 10px; min-width: 0; }
  .st-advanced summary { padding: 12px; cursor: pointer; font-size: 14px; font-weight: 600; min-height: 44px; box-sizing: border-box; }
  .st-advanced-body { padding: 4px 12px 14px; display: flex; flex-direction: column; gap: 12px; min-width: 0; }
  .st-field-err { color: var(--vl-red); font-size: 13px; }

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
