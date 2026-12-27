<script>
  // Barra de andamento de um processo longo. value 0 a 100 mostra a porcentagem;
  // null mostra só que algo está andando, sem inventar número.
  export let value = null;
  export let label = 'Andamento';
  $: known = typeof value === 'number' && value >= 0;
  $: clamped = known ? Math.min(100, Math.round(value)) : 0;
</script>

<div class="progress" class:indeterminate={!known}>
  <div class="vl-progress" role="progressbar" aria-label={label}
    aria-valuemin="0" aria-valuemax="100"
    aria-valuenow={known ? clamped : undefined} aria-valuetext={known ? `${clamped}%` : 'em andamento'}>
    <i style={known ? `width: ${clamped}%` : ''}></i>
  </div>
  {#if known}<span class="percent">{clamped}%</span>{/if}
</div>

<style>
  .progress { display: grid; gap: 4px; margin-top: 8px; }
  .vl-progress { margin-top: 0; }
  .percent { font-size: 12px; color: var(--vl-text-muted); font-variant-numeric: tabular-nums; }
  /* Sem porcentagem: um trecho de cor percorre a barra. */
  .indeterminate .vl-progress > i { width: 35%; animation: slide 1.6s ease-in-out infinite; }
  @keyframes slide { from { transform: translateX(-100%); } to { transform: translateX(300%); } }
  @media (prefers-reduced-motion: reduce) {
    .indeterminate .vl-progress > i { animation: none; width: 100%; opacity: 0.45; }
  }
</style>
