<script>
  // Rotas do painel [C18]: principal + extras persistidas, esperado x ativo no Traefik.
  import { onMount } from 'svelte';
  import { Route } from 'lucide-svelte';
  import { api, apiPost } from '../../../lib/api.js';
  import { t } from '../../../lib/i18n.js';
  import Loading from '../../../components/Loading.svelte';

  let state = null;
  let extras = [];
  let busy = false;
  let error = '';
  let info = '';

  async function load() {
    try {
      state = await api('/api/panel/routes');
      extras = [...(state.extras || [])];
    } catch (e) { error = e.message; }
  }
  onMount(load);

  async function save() {
    busy = true; error = ''; info = '';
    try {
      const r = await apiPost('/api/panel/routes', { extras: extras.map((x) => x.trim()).filter(Boolean) });
      info = r.message;
      await load();
    } catch (e) { error = e.message; }
    finally { busy = false; }
  }
</script>

<div class="panel vl-glass">
  <div class="panel-head"><h3><Route size={16} /> {$t('routes.panelTitle')}</h3></div>
  <p class="muted">{$t('routes.panelHelp')}</p>
  {#if !state && !error}
    <Loading text="Lendo as rotas do painel…" />
  {:else if state?.domain}
    <ul class="lista">
      {#each state.routes as route}
        <li><code>{route.host}</code>{#if route.primary} · {$t('routes.primary')}{/if}
          · <span class:bad={!route.active}>{route.active ? $t('routes.active') : $t('routes.inactive')}</span></li>
      {/each}
    </ul>
    {#each extras as extra, i}
      <div class="row">
        <input class="vl-input" bind:value={extras[i]} disabled={busy} autocomplete="off" spellcheck="false" placeholder="home" />
        <code>.{state.domain}</code>
        <button class="vl-btn vl-btn-sm" disabled={busy} on:click={() => (extras = extras.filter((_, j) => j !== i))}>{$t('routes.remove')}</button>
      </div>
    {/each}
    <div class="row">
      <button class="vl-btn vl-btn-sm" disabled={busy} on:click={() => (extras = [...extras, ''])}>{$t('routes.add')}</button>
      <button class="vl-btn vl-btn-primary vl-btn-sm" disabled={busy} on:click={save}>{$t('routes.savePanel')}</button>
    </div>
  {/if}
  {#if error}<p class="msg-error" role="alert">{error}</p>{/if}
  {#if info}<p class="muted">{info}</p>{/if}
</div>

<style>
  .row { display: flex; align-items: center; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
  .lista { margin: 8px 0; padding-left: 18px; font-size: 13px; }
  .bad { color: var(--vl-amber); }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
</style>
