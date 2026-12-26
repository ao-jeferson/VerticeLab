<script>
  // As telas que não têm aba própria, na ordem da barra lateral.
  import { ChevronRight, Moon, Sun, UserCircle } from 'lucide-svelte';
  import { navFor } from '../nav.js';
  import { activeRoute, settingsSection, themeState } from '../store.js';
  import { health, me } from '../../lib/live.js';
  import { t } from '../../lib/i18n.js';

  $: items = navFor($me.data?.role).filter((i) => !['inicio', 'loja'].includes(i.id));
  $: dark = $themeState.mode === 'dark';

  function openAccount() {
    settingsSection.set('geral');
    activeRoute.set('configuracoes');
  }
</script>

<h1>Mais</h1>

<button type="button" class="row alone vl-glass" on:click={openAccount}>
  <UserCircle size={22} />
  <span class="label"><strong>{$me.data?.username ?? '—'}</strong><small>{$me.data?.role === 'admin' ? 'Administrador' : 'Usuário'} · conta e sessão</small></span>
  <ChevronRight size={16} />
</button>

<div class="list vl-glass">
  {#each items as item (item.id)}
    <button type="button" class="row" on:click={() => activeRoute.set(item.id)}>
      <svelte:component this={item.icon} size={19} />
      <span class="label">{$t(item.labelKey)}</span>
      <ChevronRight size={16} />
    </button>
  {/each}
  <button type="button" class="row" on:click={() => themeState.update((s) => ({ ...s, mode: dark ? 'light' : 'dark' }))}>
    {#if dark}<Sun size={18} />{:else}<Moon size={18} />{/if}
    <span class="label">{dark ? 'Usar tema claro' : 'Usar tema escuro'}</span>
  </button>
</div>

<p>VerticeLab v{$health.data?.version ?? '—'}</p>

<style>
  h1 { margin: 0; font-size: 24px; }
  .list { border-radius: 16px; overflow: hidden; }
  .row { display: flex; align-items: center; gap: 14px; width: 100%; min-height: 54px; padding: 8px 16px; border: 0; background: none; color: var(--vl-text); font: inherit; font-size: 15px; text-align: left; cursor: pointer; }
  .row + .row { border-top: 1px solid var(--vl-border); }
  .row:hover { background: var(--vl-surface-hover); }
  .row:focus-visible { outline: 2px solid var(--vl-accent); outline-offset: -2px; }
  .alone { border: 1px solid var(--vl-border); border-radius: 16px; background: var(--vl-surface); }
  .label { flex: 1; min-width: 0; }
  .label small { display: block; font-size: 12.5px; color: var(--vl-text-muted); }
  p { margin: 0; font-size: 12px; color: var(--vl-text-muted); text-align: center; }
</style>
