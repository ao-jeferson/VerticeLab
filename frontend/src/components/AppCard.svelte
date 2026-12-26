<script>
  // Cartão de um app: clicar abre o app em outra aba, e o menu abre o painel lateral.
  // Parado ou com vários endereços, o cartão inteiro leva ao painel, onde dá para iniciar ou escolher.
  import { ExternalLink, MoreVertical } from 'lucide-svelte';
  import SelfhIcon from '../template/components/SelfhIcon.svelte';
  import { openAppPanel } from '../template/store.js';
  import { iconSlug, STATES } from '../lib/apps.js';
  export let app;
  export let compact = false;

  $: state = STATES[app.state];
  $: opens = app.url && app.state !== 'stopped';
</script>

<article class="card vl-glass" class:compact>
  <svelte:element
    this={opens ? 'a' : 'button'}
    class="main"
    href={opens ? app.url : undefined}
    target={opens ? '_blank' : undefined}
    rel={opens ? 'noreferrer' : undefined}
    type={opens ? undefined : 'button'}
    role={opens ? 'link' : 'button'}
    title={opens ? `Abrir ${app.name}` : `Detalhes de ${app.name}`}
    on:click={() => opens || openAppPanel(app)}
  >
    <span class="icon"><SelfhIcon slug={iconSlug(app.image || app.name)} alt="" size={compact ? 22 : 30} /></span>
    <span class="text">
      <strong>{app.name}</strong>
      <span class="state {state.tone}"><span class="vl-dot vl-dot-{state.tone}"></span> {state.label}</span>
      {#if !compact}<span class="host"><span>{app.host}</span>{#if opens}<ExternalLink size={12} />{/if}</span>{/if}
    </span>
  </svelte:element>
  <button type="button" class="more" aria-label={`Detalhes e controles de ${app.name}`} title="Detalhes e controles" on:click={() => openAppPanel(app)}><MoreVertical size={16} /></button>
</article>

<style>
  .card { position: relative; border-radius: 14px; min-width: 0; }
  .card:hover { border-color: var(--vl-border-strong); }
  .main { display: flex; align-items: flex-start; gap: 12px; width: 100%; height: 100%; padding: 14px 44px 14px 14px; border: 0; border-radius: inherit; background: none; color: inherit; font: inherit; text-align: left; text-decoration: none; cursor: pointer; }
  .main:focus-visible, .more:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: -2px; }
  .icon { flex: none; display: grid; place-items: center; width: 46px; height: 46px; border-radius: 12px; background: var(--vl-surface-hover); }
  .text { display: flex; flex-direction: column; gap: 4px; min-width: 0; flex: 1; }
  strong { font-size: 15px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .state { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; }
  .state.green { color: var(--vl-green); }
  .state.red { color: var(--vl-red); }
  .state.blue { color: var(--vl-text-muted); }
  .state.amber { color: var(--vl-amber); }
  .host { display: flex; align-items: center; gap: 5px; font-size: 12px; color: var(--vl-text-muted); min-width: 0; }
  .host span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .more { position: absolute; top: 8px; right: 8px; display: grid; place-items: center; width: 34px; height: 34px; border: 0; border-radius: 9px; background: none; color: var(--vl-text-muted); cursor: pointer; }
  .more:hover { background: var(--vl-surface-hover); color: var(--vl-text); }
  .compact .main { align-items: center; gap: 10px; padding: 8px 40px 8px 8px; }
  .compact .icon { width: 34px; height: 34px; border-radius: 9px; }
  .compact .text { gap: 1px; }
  .compact strong { font-size: 13.5px; }
  .compact .state { font-size: 11.5px; }
</style>
