<script>
  // Quanto falta até uma data. Atualiza a cada segundo; passada a data, mostra "chegou".
  import { onDestroy } from 'svelte';
  import { t, locale } from '../../lib/i18n.js';
  export let widget;
  let now = Date.now();
  const timer = setInterval(() => (now = Date.now()), 1000);
  onDestroy(() => clearInterval(timer));

  $: end = new Date(widget.target).getTime();
  $: left = Math.max(0, end - now);
  $: days = Math.floor(left / 86400000);
  $: hours = Math.floor((left % 86400000) / 3600000);
  $: minutes = Math.floor((left % 3600000) / 60000);
  $: seconds = Math.floor((left % 60000) / 1000);
  $: done = Number.isFinite(end) && end <= now;
</script>

<section class="widget vl-glass">
  <div class="name">{widget.title}</div>
  {#if done}
    <div class="big">{$t('hm.w.countdown.arrived')}</div>
  {:else}
    <div class="big">{days.toLocaleString($locale)} <span class="unit">{$t(days === 1 ? 'hm.w.countdown.day' : 'hm.w.countdown.days')}</span></div>
    <div class="muted">{String(hours).padStart(2, '0')}:{String(minutes).padStart(2, '0')}:{String(seconds).padStart(2, '0')}</div>
  {/if}
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 4px; min-width: 0; padding: 16px; border-radius: 10px; }
  .name { font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
  .big { font-size: 28px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .unit { font-size: 14px; font-weight: 400; color: var(--vl-text-muted); }
  .muted { font-size: 13px; color: var(--vl-text-muted); font-variant-numeric: tabular-nums; }
</style>
