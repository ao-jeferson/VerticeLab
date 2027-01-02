<script>
  // Data e hora de agora, com o fuso do aparelho. Atualiza a cada segundo.
  import { onDestroy } from 'svelte';
  import { locale } from '../../lib/i18n.js';
  let now = new Date();
  const timer = setInterval(() => (now = new Date()), 1000);
  onDestroy(() => clearInterval(timer));
</script>

<section class="widget vl-glass">
  <div class="time">{now.toLocaleTimeString($locale, { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</div>
  <div class="muted">{now.toLocaleDateString($locale, { weekday: 'long', day: 'numeric', month: 'long' })}</div>
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 4px; min-width: 0; padding: 16px; border-radius: 10px; }
  .time { font-size: 28px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .muted { font-size: 13px; color: var(--vl-text-muted); text-transform: capitalize; }
</style>
