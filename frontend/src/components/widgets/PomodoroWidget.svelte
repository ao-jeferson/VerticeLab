<script>
  // Temporizador Pomodoro: 25 minutos de foco e 5 de pausa, no próprio aparelho. Nada vai ao servidor.
  import { onDestroy } from 'svelte';
  import { Pause, Play, RotateCcw } from 'lucide-svelte';
  export let widget;

  const FOCUS = 25 * 60;
  const BREAK = 5 * 60;
  let phase = 'foco';
  let left = FOCUS;
  let running = false;
  let timer = null;

  function tick() {
    if (left > 1) { left -= 1; return; }
    stop();
    phase = phase === 'foco' ? 'pausa' : 'foco';
    left = phase === 'foco' ? FOCUS : BREAK;
    if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
      new Notification(phase === 'foco' ? 'Hora de focar' : 'Hora da pausa');
    }
  }

  function start() { if (!timer) { running = true; timer = setInterval(tick, 1000); } }
  function stop() { running = false; clearInterval(timer); timer = null; }
  function reset() { stop(); phase = 'foco'; left = FOCUS; }
  onDestroy(stop);

  $: mm = String(Math.floor(left / 60)).padStart(2, '0');
  $: ss = String(left % 60).padStart(2, '0');
</script>

<section class="widget vl-glass" aria-label={`Temporizador ${widget.title}`}>
  <header><strong>{widget.title}</strong><small>{phase === 'foco' ? 'Foco' : 'Pausa'}</small></header>
  <div class="time" role="timer" aria-live="off">{mm}:{ss}</div>
  <div class="actions">
    {#if running}
      <button type="button" class="vl-btn vl-btn-sm" on:click={stop}><Pause size={14} /> Pausar</button>
    {:else}
      <button type="button" class="vl-btn vl-btn-sm vl-btn-primary" on:click={start}><Play size={14} /> Iniciar</button>
    {/if}
    <button type="button" class="vl-btn vl-btn-sm" on:click={reset}><RotateCcw size={14} /> Zerar</button>
  </div>
</section>

<style>
  .widget { display: flex; flex-direction: column; gap: 10px; min-width: 0; padding: 16px; border-radius: 10px; }
  header { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 14px; }
  small { font-size: 12px; color: var(--vl-text-muted); }
  .time { font-size: 34px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .actions .vl-btn { display: inline-flex; align-items: center; gap: 6px; }
</style>
