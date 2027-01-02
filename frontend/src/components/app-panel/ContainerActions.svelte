<script>
  // Controle de um container só, para apps que têm vários.
  import { Play, RotateCw, Square } from 'lucide-svelte';
  import { ACTION_LABELS, containerAction } from '../../lib/app-actions.js';
  import { t } from '../../lib/i18n.js';
  import Loading from '../Loading.svelte';
  export let container;

  const ICONS = { start: Play, stop: Square, restart: RotateCw };
  let busy = false;
  let error = '';
  $: actions = ['running', 'restarting'].includes(container.status) ? ['restart', 'stop'] : ['start'];

  async function run(action) {
    busy = true; error = '';
    try { await containerAction(container.name, action); } catch (e) { error = e.message; }
    busy = false;
  }
</script>

<div class="group">
  {#if busy}<Loading inline />{:else}
    {#each actions as a (a)}
      <button type="button" title={$t(ACTION_LABELS[a][0])} aria-label={`${$t(ACTION_LABELS[a][0])} ${container.name}`} on:click={() => run(a)}><svelte:component this={ICONS[a]} size={14} /></button>
    {/each}
  {/if}
</div>
{#if error}<p role="alert">{error}</p>{/if}

<style>
  .group { flex: none; display: flex; gap: 4px; }
  button { display: grid; place-items: center; width: 30px; height: 30px; border: 1px solid var(--vl-border); border-radius: 8px; background: none; color: var(--vl-text); cursor: pointer; }
  button:hover { background: var(--vl-surface-hover); }
  p { flex-basis: 100%; margin: 0; font-size: 12px; color: var(--vl-red); overflow-wrap: anywhere; }
</style>
