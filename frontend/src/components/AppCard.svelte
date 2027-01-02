<script>
  // Cartão de um app: clicar abre o app em outra aba, e o menu abre o painel lateral.
  // Parado ou com vários endereços, o cartão inteiro leva ao painel, onde dá para iniciar ou escolher.
  import { ArrowUpCircle, ExternalLink, Pin } from 'lucide-svelte';
  import ContainerMenu from './ContainerMenu.svelte';
  import SelfhIcon from '../template/components/SelfhIcon.svelte';
  import { openAppPanel, themeState } from '../template/store.js';
  import { STATES } from '../lib/apps.js';
  import { openContainerApp, openContainerAppAs } from '../lib/open-app.js';
  import { t } from '../lib/i18n.js';
  import { isAdmin } from '../lib/live.js';
  export let app;
  export let compact = false;
  // [C22] 'atrio' ícones grandes; 'tile' cards [C3]; 'list' lista; 'compact' compacto denso.
  export let variant = '';
  export let size = 'medio'; // pequeno | medio | grande [C22]
  export let showDomain = true;
  export let showState = true;
  export let showDescription = false;
  // [C20] Ocultar/Mostrar no menu ...; a tela dona passa estado e ação ([C16]).
  export let hidden = false;
  export let onToggleHidden = null;
  export let pinned = false;
  export let onTogglePin = null;
  export let groups = [];
  export let currentGroup = null;
  export let onMoveToGroup = null;
  export let onCreateGroup = null;
  $: tile = variant === 'tile';
  $: list = variant === 'list';
  $: atrio = variant === 'atrio';
  $: dense = variant === 'compact' || compact;
  $: iconSize = atrio ? (size === 'grande' ? 64 : size === 'pequeno' ? 44 : 54)
    : tile ? (size === 'grande' ? 48 : size === 'pequeno' ? 32 : 40)
    : dense || list ? (size === 'grande' ? 28 : 22)
    : $themeState.iconStyle === 'square' ? 36 : 30;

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

<article class="card vl-glass" class:compact={dense} class:tile class:list class:atrio class:size-pequeno={size === 'pequeno'} class:size-grande={size === 'grande'}>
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
    <span class="icon" class:square={$themeState.iconStyle === 'square'}><SelfhIcon slug={app.icon} alt="" size={iconSize} /></span>
    <span class="text">
      <strong lang="en">{app.name}{#if pinned} <span class="pin-badge" title={$t('grid.pinned')}><Pin size={12} /></span>{/if}</strong>
      {#if showState}<span class="state {state.tone}"><span class="vl-dot vl-dot-{state.tone}"></span> {$t(state.labelKey)}</span>{/if}
      {#if app.update}<span class="new"><ArrowUpCircle size={13} /> {$t('av.update.newVersion')}</span>{/if}
      {#if app.accessory}<span class="accessory">{app.accessory.parent ? `${$t('app.accessoryOf')} ${app.accessory.parent}` : $t('app.accessory')}</span>{/if}
      {#if showDescription && app.description}<span class="desc">{app.description}</span>{/if}
      {#if showDomain && (app.host || opens)}<span class="host" title={app.host ?? undefined}>{#if app.host}<span>{app.host}</span>{/if}{#if opens}<span class="open-label" title="Abrir em outra aba"><ExternalLink size={12} /></span>{/if}</span>{/if}
    </span>
  </svelte:element>
  <span class="more-wrap"><ContainerMenu name={app.name} {hidden} url={app.url ?? ''} canOpen={!!opens}
    onDetails={() => openAppPanel(app, tab)} {onToggleHidden}
    onOpenTab={() => openContainerAppAs(app, () => openAppPanel(app, tab), 'tab')}
    onOpenWindow={() => openContainerAppAs(app, () => openAppPanel(app, tab), 'window')}
    {pinned} {onTogglePin} {groups} {currentGroup} {onMoveToGroup} {onCreateGroup} /></span>
</article>

<style>
  .card { position: relative; border-radius: 10px; min-width: 0; }
  .card:hover { border-color: var(--vl-border-strong); }
  .main { display: flex; align-items: flex-start; gap: 12px; width: 100%; height: 100%; padding: 14px 44px 14px 14px; border: 0; border-radius: inherit; background: none; color: inherit; font: inherit; text-align: left; text-decoration: none; cursor: pointer; }
  .main:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: -2px; }
  .icon { flex: none; display: grid; place-items: center; width: 46px; height: 46px; border-radius: 10px; background: var(--vl-surface-hover); }
  .icon.square { width: 56px; height: 56px; border-radius: 10px; background: linear-gradient(var(--vl-accent-soft), var(--vl-accent-soft)), var(--vl-surface); border: 1px solid var(--vl-border); }
  .text { display: flex; flex-direction: column; gap: 4px; min-width: 0; flex: 1; }
  /* Nome inteiro: quebra em quantas linhas precisar, sem reticências. */
  strong { font-size: 14px; font-weight: 600; line-height: 1.3; letter-spacing: -0.01em; overflow-wrap: anywhere; word-break: normal; hyphens: auto; }
  .pin-badge { display: inline-flex; vertical-align: -1px; color: var(--vl-accent-text); }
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
  .compact .icon { width: 44px; height: 44px; border-radius: 10px; }
  .desc { font-size: 12px; color: var(--vl-text-muted); overflow-wrap: anywhere; }
  .open-label { display: inline-flex; align-items: center; margin-left: auto; flex: none; color: var(--vl-accent-text); }
  .compact .icon.square { width: 48px; height: 48px; border-radius: 10px; }
  .compact .text { gap: 1px; }
  .compact strong { font-size: 14px; }
  .compact .state { font-size: 12px; }
  /* Card estilo Átrio: ícone protagonista no topo, nome e estado centrados, menu discreto. */
  .tile .main { flex-direction: column; align-items: center; text-align: center; gap: 8px; padding: 18px 12px 14px; }
  .tile .icon, .tile .icon.square { width: 68px; height: 68px; border-radius: 10px; }
  .tile .text { align-items: center; width: 100%; }
  .tile strong { font-size: 15px; }
  .tile .state, .tile .new { justify-content: center; }
  .tile .host { justify-content: center; }
  /* Domínio inteiro, quebrando em vez de truncar com reticências. */
  .tile .host span { overflow: visible; text-overflow: clip; white-space: normal; overflow-wrap: anywhere; }
  .tile .more-wrap { top: 4px; right: 4px; }
  /* Lista: uma linha por app, ícone pequeno e texto à esquerda. */
  .list .main { align-items: center; gap: 12px; padding: 10px 48px 10px 12px; }
  .list .icon, .list .icon.square { width: 44px; height: 44px; border-radius: 10px; }
  .list .text { gap: 2px; }
  /* [C22] Átrio: ícone grande protagonista, nome centrado, resto discreto. */
  .atrio .main { flex-direction: column; align-items: center; text-align: center; gap: 8px; padding: 20px 10px 14px; }
  .atrio .icon, .atrio .icon.square { width: 88px; height: 88px; border-radius: 10px; }
  .atrio.size-pequeno .icon, .atrio.size-pequeno .icon.square { width: 72px; height: 72px; border-radius: 10px; }
  .atrio.size-grande .icon, .atrio.size-grande .icon.square { width: 108px; height: 108px; border-radius: 10px; }
  .atrio .text { align-items: center; width: 100%; }
  .atrio strong { font-size: 15px; }
  .atrio .state, .atrio .new { justify-content: center; }
  .atrio .host { justify-content: center; }
  .atrio .host span { overflow: visible; text-overflow: clip; white-space: normal; overflow-wrap: anywhere; }
  .atrio .more-wrap { top: 4px; right: 4px; }
  /* [C22] Tamanhos nos outros modos. */
  .size-pequeno .main { padding-top: 10px; padding-bottom: 10px; }
  .size-pequeno strong { font-size: 13px; }
  .size-grande strong { font-size: 16px; }
  .tile.size-pequeno .icon, .tile.size-pequeno .icon.square { width: 56px; height: 56px; }
  .tile.size-grande .icon, .tile.size-grande .icon.square { width: 82px; height: 82px; }
  .list.size-grande .main, .compact.size-grande .main { padding-top: 14px; padding-bottom: 14px; }
  .compact .main { padding-top: 6px; padding-bottom: 6px; }
  .compact .desc { font-size: 11px; }
</style>
