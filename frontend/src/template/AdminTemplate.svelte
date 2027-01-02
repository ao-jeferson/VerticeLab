<script>
  import { onMount } from 'svelte';
  import './template.css';
  import { themeState, resolvedTheme, hostDetail, appPanel, searchOpen, shortcutForm, widgetsDialog, WALLPAPERS, activeRoute, settingsSection } from './store.js';
  import { hashForRoute, placeForRoute, routeForHash } from '../lib/redesenho-nav.js';
  import { get } from 'svelte/store';
  import { resolveTheme } from '../lib/contrast.js';
  import { uploadUrl } from '../lib/wallpaper-upload.js';
  import { measureWallpaper } from '../lib/wallpaper.js';
  import Sidebar from './components/Sidebar.svelte';
  import HostMetricDetail from '../components/HostMetricDetail.svelte';
  import Topbar from './components/Topbar.svelte';
  import AlertBanner from './components/AlertBanner.svelte';
  import { setLocale } from '../lib/i18n.js';
  import LoginView from './views/LoginView.svelte';
  import Screen from './Screen.svelte';
  import MobileShell from './mobile/MobileShell.svelte';
  import SetupWizard from '../components/SetupWizard.svelte';
  import SetupProblem from '../components/SetupProblem.svelte';
  import { api } from '../lib/api.js';
  import Loading from '../components/Loading.svelte';
  import StorageDetail from '../components/StorageDetail.svelte';
  import SensorsDetail from '../components/SensorsDetail.svelte';
  import AppPanel from '../components/app-panel/AppPanel.svelte';
  import SearchDialog from '../components/SearchDialog.svelte';
  import ShortcutForm from '../components/ShortcutForm.svelte';
  import WidgetsDialog from '../components/widgets/WidgetsDialog.svelte';
  import WhatsNewModal from '../components/WhatsNewModal.svelte';
  import ContextMenu from '../components/ContextMenu.svelte';

  let isSmallScreen = false;

  // Sessão e assistente de primeiro uso, pela API real.
  // Sem sessão (401), manda para o login. Com banco respondendo e configuração pendente, mostra o assistente.
  // Primeiro acesso: o assistente aparece sozinho, sem login e sem o template em volta.
  // Login só vira a tela principal depois que o assistente conclui.
  let user = null, setupStatus = null, loaded = false;
  $: setupPending = !!setupStatus && setupStatus.db_ok && !setupStatus.complete;
  // Sem resposta do painel ou do banco não dá para saber a etapa: mostra o problema, não o login.
  $: setupProblem = !setupStatus || (!setupStatus.db_ok && !setupStatus.complete);
  // Tela limpa (sem barra, topbar, papel de parede ou dados de exemplo) enquanto não há sessão ou o assistente está pendente.
  $: bare = !loaded || setupProblem || setupPending || !user;

  // Rota padrão: sem data de instalação no infra/.env, o assistente; com ela, o login.
  async function loadSession() {
    const status = await api('/api/setup/status').catch(() => null);
    setupStatus = status;
    const pending = !!status && status.db_ok && !status.complete;
    if (!pending) {
      user = await api('/api/auth/me').catch(() => null);
      if (user?.language) setLocale(user.language);
    }
    loaded = true;
  }

  // Ao concluir o assistente, a sessão aberta na criação do administrador é encerrada:
  // o login vira a tela principal.
  async function setupDone() {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' }).catch(() => null);
    setupStatus = { ...setupStatus, complete: true };
    user = null;
    loaded = true;
  }

  // Administrador já criado, mas sem sessão: entra antes de retomar o assistente.
  $: setupLogin = setupPending && !setupStatus.needs_account && !setupStatus.authenticated;

  async function onLogin() {
    if (setupPending) { await loadSession(); return; }
    user = await api('/api/auth/me').catch(() => null);
    if (user?.language) setLocale(user.language);
  }

  // ---- Hash real (redesenho): #/inicio #/apps #/sistema/hosts ... ----
  let lastHash = '';
  function applyHash() {
    if (get(themeState).shell !== 'redesenho') return;
    const target = routeForHash(location.hash);
    if (!target) {
      // Hash morto/desconhecido cai no Inicio, nunca numa tela que nao promete.
      if (location.hash) history.replaceState(null, '', '#/inicio');
      activeRoute.set('inicio-apps');
      lastHash = '#/inicio';
      return;
    }
    lastHash = location.hash || '#/inicio';
    if (target.section) settingsSection.set(target.section);
    activeRoute.set(target.route);
  }
  function syncHash() {
    if (get(themeState).shell !== 'redesenho') return;
    const hash = hashForRoute(get(activeRoute), get(settingsSection));
    if (hash === location.hash || hash === lastHash) { lastHash = hash; return; }
    lastHash = hash;
    history.pushState(null, '', hash);
  }

  onMount(() => {
    loadSession();
    if (get(themeState).shell === 'redesenho') {
      if (location.hash) applyHash();
      else if (get(activeRoute) === 'inicio') {
        // Sem hash, a porta de entrada do redesenho e o Inicio (nao a Visao Geral).
        activeRoute.set('inicio-apps');
        lastHash = '#/inicio';
        history.replaceState(null, '', '#/inicio');
      } else {
        lastHash = hashForRoute(get(activeRoute), get(settingsSection));
        history.replaceState(null, '', lastHash);
      }
    }
    const stopRoute = activeRoute.subscribe(syncHash);
    const stopSection = settingsSection.subscribe(syncHash);
    window.addEventListener('hashchange', applyHash);
    const mq = window.matchMedia('(max-width: 768px)');
    isSmallScreen = mq.matches;
    const handler = (e) => (isSmallScreen = e.matches);
    mq.addEventListener('change', handler);
    return () => {
      mq.removeEventListener('change', handler);
      stopRoute();
      stopSection();
      window.removeEventListener('hashchange', applyHash);
    };
  });

  // Imagem enviada exige sessão: antes do login a tela fica sem papel de parede.
  $: sentUrl = uploadUrl($themeState.wallpaperId);
  $: currentWp = sentUrl
    ? { url: bare ? '' : sentUrl }
    : WALLPAPERS.find((w) => w.id === $themeState.wallpaperId) || WALLPAPERS[0];
  $: showMobile = isSmallScreen || $themeState.mobilePreview;
  // Cores resolvidas contra o fundo real, para o texto continuar legível (ver lib/contrast.js).
  let extremes = [];
  let measuring = '';
  async function measure(url) {
    measuring = url;
    if (!url) { extremes = []; return; }
    const result = await measureWallpaper(url);
    if (measuring === url) extremes = result;
  }
  $: measure(currentWp.url);
  $: resolvedTheme.set(resolveTheme({ ...$themeState, extremes }));
  $: styleVars = Object.entries($resolvedTheme.vars).map(([k, v]) => `${k}: ${v}`).join('; ');

  function onKey(e) {
    // Dentro do terminal, Ctrl+K é um comando do shell.
    if (bare || !(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || e.key.toLowerCase() !== 'k' || e.target.closest?.('.xterm')) return;
    e.preventDefault();
    searchOpen.set(true);
  }
</script>

<svelte:window on:keydown={onKey} />

<div
  class="vl-root"
  data-theme={$themeState.mode}
  data-shell={$themeState.shell ?? 'redesenho'}
  data-place={placeForRoute($activeRoute, $settingsSection)}
  style={styleVars}
>
    {#if currentWp.url}
      <div
        class="vl-wallpaper"
        style="background-image: url({currentWp.url})"
      ></div>
    {/if}
    <div class="vl-backdrop"></div>
  {#if bare}
    <main class="vl-bare">
      {#if !loaded}
        <div class="boot"><Loading text="Carregando…" /></div>
      {:else if setupProblem}
        <SetupProblem status={setupStatus} onRetry={loadSession} />
      {:else if setupLogin}
        <LoginView resuming on:login={onLogin} />
      {:else if setupPending}
        <SetupWizard status={setupStatus} on:done={setupDone} on:login={() => (setupStatus = { ...setupStatus, needs_account: false, authenticated: false })} on:reset={() => location.reload()} />
      {:else}
        <LoginView on:login={onLogin} />
      {/if}
    </main>
  {:else if showMobile}
    <MobileShell />
  {:else if $themeState.shell === 'redesenho'}
    <!-- Uma navegacao so: lateral inteira a esquerda; o topo e so utilidade
         (titulo, busca Ctrl+K, sino, tema) sobre o conteudo. -->
    <div class="desktop-layout redesenho">
      <Sidebar />
      <div class="desktop-main">
        <Topbar />
        <main class="content">
          <Screen />
        </main>
      </div>
    </div>
  {:else}
    <div class="desktop-layout">
      <Topbar />
      <AlertBanner />
      <div class="desktop-body">
        <Sidebar />
        <main class="content">
          <Screen />
        </main>
      </div>
    </div>
  {/if}
  {#if !bare}
    <WhatsNewModal />
  {/if}
  {#if !bare && ['cpu', 'memory', 'containers', 'uptime'].includes($hostDetail)}
    <HostMetricDetail kind={$hostDetail} onClose={() => hostDetail.set(null)} />
  {:else if !bare && $hostDetail === 'sensors'}
    <SensorsDetail onClose={() => hostDetail.set(null)} />
  {:else if !bare && $hostDetail === 'storage'}
    <StorageDetail onClose={() => hostDetail.set(null)} />
  {/if}
  {#if !bare && $appPanel}
    {#key $appPanel}<AppPanel appKey={$appPanel.key} tab={$appPanel.tab} action={$appPanel.action} onClose={() => appPanel.set(null)} />{/key}
  {/if}
  {#if !bare && $shortcutForm}<ShortcutForm onClose={() => shortcutForm.set(false)} />{/if}
  {#if !bare && $widgetsDialog}<WidgetsDialog city={$widgetsDialog.city} onClose={() => widgetsDialog.set(null)} />{/if}
  {#if !bare && $searchOpen}<SearchDialog onClose={() => searchOpen.set(false)} />{/if}
  <ContextMenu canSearch={!bare} canSettings={!bare} />
</div>

<style>
  .vl-root {
    min-height: 100vh;
    position: relative;
    color: var(--vl-text);
    background: var(--vl-bg);
    color-scheme: dark;
  }

  .vl-root[data-theme='light'] { color-scheme: light; }

  .vl-wallpaper {
    position: fixed;
    inset: 0;
    background-size: cover;
    background-position: center;
    z-index: 0;
    /* [C14] O desfoque escolhido é do papel de parede; a escala esconde a borda borrada. */
    filter: blur(var(--vl-blur)) saturate(1.05);
    transform: scale(1.06);
  }

  .vl-backdrop {
    position: fixed;
    inset: 0;
    background: var(--vl-veil);
    z-index: 0;
  }

  .desktop-layout,
  :global(.mobile-shell) {
    position: relative;
    z-index: 1;
  }

  .desktop-layout {
    height: 100vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    /* [C14] Sem fundo opaco aqui: era ele que cobria papel de parede e véu e
       matava a transparência/vidro dos painéis no desktop. A base é .vl-root. */
    background: transparent;
  }

  .desktop-layout.redesenho { flex-direction: row; }
  .desktop-main {
    flex: 1; min-width: 0; min-height: 0;
    display: flex; flex-direction: column;
  }
  .desktop-body {
    flex: 1;
    min-height: 0;
    display: flex;
    align-items: stretch;
  }

  .content {
    flex: 1;
    min-width: 0;
    min-height: 0;
    overflow-y: auto;
    padding: 0 4px 18px;
  }

  /* Telas antigas ganham respiro dentro do shell operacional; a Visão Geral
     já traz o próprio espaçamento e fica rente às bordas como no mockup. */
  .content > :global(section:not(.overview)) {
    padding: 18px;
  }

  .boot { min-height: 100vh; display: grid; place-items: center; }

</style>
