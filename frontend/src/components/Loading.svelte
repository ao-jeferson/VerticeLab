<script>
  // Espera única do painel: a marca e um carrinho percorrendo a estrada.
  // inline: dentro de botões e linhas de texto, só o carrinho. Sem inline: bloco centralizado, com texto abaixo.
  export let text = '';
  export let inline = false;
</script>

<span class="loading" class:inline role="status">
  {#if inline}
    <svg viewBox="0 0 30 17" aria-hidden="true">
      <path class="road" d="M0 16H30" />
      <g transform="translate(3 1)">
        <g class="body">
          <path class="fill" fill-rule="evenodd" d="M1 11V7.6Q1 6.4 2.2 6.2L5.4 5.6L8 2Q8.7 1 10 1H14.6Q15.8 1 16.5 2L19 5.6L21.8 6.3Q23 6.6 23 7.8V11H20.7A3.2 3.2 0 0 0 14.3 11H9.7A3.2 3.2 0 0 0 3.3 11ZM7.6 5.6H11.3V2.8H9.6ZM12.9 5.6H16.6L14.6 2.8H12.9Z" />
        </g>
        <circle class="fill" cx="6.5" cy="11.4" r="2.4" /><circle class="fill" cx="17.5" cy="11.4" r="2.4" />
      </g>
    </svg>
  {:else}
    <svg viewBox="0 0 168 76" aria-hidden="true">
      <path class="brand" transform="translate(54 -7) scale(2.5)" d="M4 5L12 19L20 5H15.5L12 11.5L8.5 5H4Z" />
      <path class="track" d="M4 66H164" />
      <path class="trail" d="M4 66H164" pathLength="100" />
      <g class="car">
        <g transform="translate(-19 44.5) scale(1.55)">
          <g class="body">
            <path class="fill" fill-rule="evenodd" d="M1 11V7.6Q1 6.4 2.2 6.2L5.4 5.6L8 2Q8.7 1 10 1H14.6Q15.8 1 16.5 2L19 5.6L21.8 6.3Q23 6.6 23 7.8V11H20.7A3.2 3.2 0 0 0 14.3 11H9.7A3.2 3.2 0 0 0 3.3 11ZM7.6 5.6H11.3V2.8H9.6ZM12.9 5.6H16.6L14.6 2.8H12.9Z" />
          </g>
          {#each [6.5, 17.5] as x}
            <g transform="translate({x} 11.4)"><g class="wheel"><circle class="wheel-rim" r="1.75" /><path class="wheel-rim" d="M-1.7 0H1.7" /></g></g>
          {/each}
        </g>
      </g>
    </svg>
  {/if}
  {#if text}<span>{text}</span>{/if}
</span>

<style>
  .loading { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; padding: 20px; font-size: 13px; color: var(--vl-text-muted); text-align: center; }
  .loading.inline { display: inline-flex; flex-direction: row; gap: 8px; padding: 0; font: inherit; color: inherit; vertical-align: middle; }
  svg { width: 168px; max-width: 100%; flex: none; overflow: hidden; }
  .inline svg { width: 2em; height: 1.15em; }

  .brand { fill: var(--vl-accent); }
  .track, .trail, .road { fill: none; stroke-width: 2; stroke-linecap: round; }
  .track { stroke: currentColor; opacity: 0.3; }
  .trail { stroke: var(--vl-accent); stroke-dasharray: 26 200; stroke-dashoffset: 26; animation: trail 2.4s linear infinite; }
  .car { color: var(--vl-text); animation: drive 2.4s linear infinite; }
  .fill { fill: currentColor; }
  .wheel-rim { fill: none; stroke: currentColor; stroke-width: 1.2; }
  .wheel { animation: spin 0.6s linear infinite; }
  .body { animation: bounce 0.5s ease-in-out infinite alternate; }

  .road { stroke: currentColor; stroke-dasharray: 5 4; animation: road 0.45s linear infinite; }

  @keyframes drive { from { transform: translateX(-20px); } to { transform: translateX(188px); } }
  /* A trilha termina na traseira do carro: 160 unidades de estrada valem 100. */
  @keyframes trail { from { stroke-dashoffset: 52; } to { stroke-dashoffset: -78; } }
  @keyframes spin { to { transform: rotate(360deg); } }
  @keyframes bounce { to { transform: translateY(-0.6px); } }
  @keyframes road { to { stroke-dashoffset: 9; } }

  /* Sem movimento: o carrinho fica parado no meio da estrada. */
  @media (prefers-reduced-motion: reduce) {
    .car, .trail, .wheel, .body, .road { animation: none; }
    .car { transform: translateX(84px); }
    .trail { stroke-dasharray: 38 200; stroke-dashoffset: 0; }
  }
</style>
