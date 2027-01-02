<script>
  import { iconSlug, statusLabel } from '../lib/apps.js';
  import SelfhIcon from '../template/components/SelfhIcon.svelte';
  // Linha única da stack do VerticeLab; abre para mostrar os containers que a formam.
  import { ChevronRight } from 'lucide-svelte';
  export let stack;
  import { prefs, toggleSection } from '../lib/prefs.js';
  import { t } from '../lib/i18n.js';
  import { sectionOpen } from '../lib/collapse.js';
  $: open = sectionOpen($prefs.collapsedSections, 'platform-stack', false);
  $: statusLabels = {
    running: $t('op.status.running'), exited: $t('op.status.exited'), created: $t('op.status.created'),
    paused: $t('op.status.paused'), restarting: $t('op.status.restarting'), removing: $t('op.status.removing'),
    dead: $t('op.status.dead'),
  };
</script>

<div class="stack">
  <div class="stack-row">
    <button class="stack-toggle" type="button" aria-expanded={open} on:click={() => toggleSection('platform-stack', false)}>
      <span class="chevron" class:open><ChevronRight size={16} /></span>
      <span class="stack-main">
        <strong>{stack.name}</strong>
        <span class="muted">{$t('op.stackSummary').replace('{running}', stack.running).replace('{total}', stack.containers.length)}</span>
      </span>
    </button>
    <slot />
  </div>
  {#if open}
    <ul>
      {#each stack.containers as c (c.name)}
        <li>
          <span class="item-name"><SelfhIcon slug={c.icon || iconSlug(c.image)} alt="" size={18} />{c.name}</span>
          <span class="item-end"><span class="muted">{statusLabel(c.status, statusLabels)}</span><slot name="item" {c} /></span>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .stack-row { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
  .stack-toggle { display: flex; align-items: center; gap: 8px; padding: 0; border: 0; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .stack-main { display: flex; flex-direction: column; gap: 2px; font-size: 14px; }
  .muted { font-size: 13px; color: var(--vl-text-muted); }
  .chevron { display: flex; transition: transform 0.15s ease; }
  .chevron.open { transform: rotate(90deg); }
  ul { list-style: none; margin: 8px 0 0; padding: 0 0 0 23px; display: flex; flex-direction: column; gap: 6px; font-size: 13px; }
  li { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .item-name { display: inline-flex; align-items: center; gap: 8px; min-width: 0; }
  .item-end { display: flex; align-items: center; gap: 10px; }
</style>
