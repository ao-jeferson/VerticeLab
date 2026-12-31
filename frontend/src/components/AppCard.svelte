<script>
  // Cartão de um app: clicar abre o app em outra aba, e o menu abre o painel lateral.
  // Parado ou com vários endereços, o cartão inteiro leva ao painel, onde dá para iniciar ou escolher.
  import { ArrowUpCircle, ExternalLink } from 'lucide-svelte';
  import ContainerMenu from './ContainerMenu.svelte';
  import SelfhIcon from '../template/components/SelfhIcon.svelte';
  import { openAppPanel, themeState } from '../template/store.js';
  import { STATES } from '../lib/apps.js';
  import { openContainerApp, openContainerAppAs } from '../lib/open-app.js';
  import { t } from '../lib/i18n.js';
  import { isAdmin } from '../lib/live.js';
  export let app;
  export let compact = false;
  // 'tile' é o card estilo Átrio da tela Apps; 'list' é a linha da visualização em lista.
  export let variant = '';
  // [C20] Ocultar/Mostrar no menu ...; a tela dona passa estado e ação ([C16]).
  export let hidden = false;
  export let onToggleHidden = null;
  $: tile = variant === 'tile';
  $: list = variant === 'list';

  // O painel do app abre direto na aba que explica a versão nova.
  $: tab = app.update && $isAdmin ? 'atualizar' : 'geral';
  $: state = STATES[app.state];
  $: opens = app.url && app.state !== 'stopped';

  // Abertura segue a preferência [C6]; Ctrl/Cmd/clique do meio mantêm o link.
  function mainClick(e) {
    if (!opens) { openAppPanel(app); return; }
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1) return;
    e.preventDefault();
    openContainerApp(app, () => openAppPanel(app, tab));
  }
</script>

<article class="card vl-glass" class:compact class:tile class:list>
  <svelte:element
    this={opens ? 'a' : 'button'}
    class="main"
    href={opens ? app.url : undefined}
    target={opens ? '_blank' : undefined}
    rel={opens ? 'noreferrer' : undefined}
    type={opens ? undefined : 'button'}
    role={opens ? 'link' : 'button'}
    title={opens ? `Abrir ${app.name}` : `Detalhes de ${app.name}`}
    on:click={mainClick}
  >
    <span class="icon" class:square={$themeState.iconStyle === 'square'}><SelfhIcon slug={app.icon} alt="" size={tile ? 40 : compact || list ? 22 : $themeState.iconStyle === 'square' ? 36 : 30} /></span>
    <span class="text">
      <strong lang="en">{app.name}</strong>
      <span class="state {state.tone}"><span class="vl-dot vl-dot-{state.tone}"></span> {state.label}</span>
      {#if app.update}<span class="new"><ArrowUpCircle size={13} /> Versão nova</span>{/if}
      {#if app.accessory}<span class="accessory">{app.accessory.parent ? `${$t('app.accessoryOf')} ${app.accessory.parent}` : $t('app.accessory')}</span>{/if}
      {#if app.description}<span class="desc">{app.description}</span>{/if}
      {#if app.host || opens}<span class="host" title={app.host ?? undefined}>{#if app.host}<span>{app.host}</span>{/if}{#if opens}<span class="open-label" title="Abrir em outra aba"><ExternalLink size={12} /></span>{/if}</span>{/if}
    </span>
  </svelte:element>
  <span class="more-wrap"><ContainerMenu name={app.name} {hidden} url={app.url ?? ''} canOpen={!!opens}
    onDetails={() => openAppPanel(app, tab)} {onToggleHidden}
    onOpenTab={() => openContainerAppAs(app, () => openAppPanel(app, tab), 'tab')}
    onOpenWindow={() => openContainerAppAs(app, () => openAppPanel(app, tab), 'window')} /></span>
</article>

<style>
  .card { position: relative; border-radius: 14px; min-width: 0; }
  .card:hover { border-color: var(--vl-border-strong); }
  .main { display: flex; align-items: flex-start; gap: 12px; width: 100%; height: 100%; padding: 14px 44px 14px 14px; border: 0; border-radius: inherit; background: none; color: inherit; font: inherit; text-align: left; text-decoration: none; cursor: pointer; }
  .main:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: -2px; }
  .icon { flex: none; display: grid; place-items: center; width: 46px; height: 46px; border-radius: 12px; background: var(--vl-surface-hover); }
  .icon.square { width: 56px; height: 56px; border-radius: 14px; background: linear-gradient(var(--vl-accent-soft), var(--vl-accent-soft)), var(--vl-surface); border: 1px solid var(--vl-border); }
  .text { display: flex; flex-direction: column; gap: 4px; min-width: 0; flex: 1; }
  /* Nome inteiro: quebra em quantas linhas precisar, sem reticências. */
  strong { font-size: 14px; font-weight: 600; line-height: 1.3; letter-spacing: -0.01em; overflow-wrap: anywhere; word-break: normal; hyphens: auto; }
  .state { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; }
  .state.green { color: var(--vl-green); }
  .state.red { color: var(--vl-red); }
  .state.blue { color: var(--vl-text-muted); }
  .state.amber { color: var(--vl-amber); }
  .accessory { font-size: 12px; color: var(--vl-text-muted); }
  .new { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--vl-accent-text); }
  .host { display: flex; align-items: center; gap: 5px; font-size: 12px; color: var(--vl-text-muted); min-width: 0; width: 100%; }
  .host > span:first-child { flex: 1; min-width: 0; }
  .host span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .more-wrap { position: absolute; top: 8px; right: 8px; z-index: 3; }
  .compact .main { align-items: center; gap: 10px; padding: 8px 40px 8px 8px; }
  .compact .icon { width: 44px; height: 44px; border-radius: 11px; }
  .desc { font-size: 12px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .open-label { display: inline-flex; align-items: center; margin-left: auto; flex: none; color: var(--vl-accent-text); }
  .compact .icon.square { width: 48px; height: 48px; border-radius: 11px; }
  .compact .text { gap: 1px; }
  .compact strong { font-size: 14px; }
  .compact .state { font-size: 12px; }
  /* Card estilo Átrio: ícone protagonista no topo, nome e estado centrados, menu discreto. */
  .tile .main { flex-direction: column; align-items: center; text-align: center; gap: 8px; padding: 18px 12px 14px; }
  .tile .icon, .tile .icon.square { width: 68px; height: 68px; border-radius: 18px; }
  .tile .text { align-items: center; width: 100%; }
  .tile strong { font-size: 15px; }
  .tile .state, .tile .new { justify-content: center; }
  .tile .host { justify-content: center; }
  /* Domínio inteiro, quebrando em vez de truncar com reticências. */
  .tile .host span { overflow: visible; text-overflow: clip; white-space: normal; overflow-wrap: anywhere; }
  .tile .desc { display: none; }
  .tile .more-wrap { top: 4px; right: 4px; }
  /* Lista: uma linha por app, ícone pequeno e texto à esquerda. */
  .list .main { align-items: center; gap: 12px; padding: 10px 48px 10px 12px; }
  .list .icon, .list .icon.square { width: 44px; height: 44px; border-radius: 11px; }
  .list .text { gap: 2px; }
  .list .desc { display: none; }
</style>
