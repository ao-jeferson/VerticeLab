<script>
  // Espera única do painel: a marca em V sendo desenhada dentro de um anel.
  // inline: dentro de botões e linhas de texto. Sem inline: bloco centralizado, com texto abaixo.
  export let text = '';
  export let inline = false;
</script>

<span class="loading" class:inline role="status">
  <svg viewBox="0 0 48 48" aria-hidden="true">
    <circle class="track" cx="24" cy="24" r="21" />
    <circle class="ring" cx="24" cy="24" r="21" pathLength="100" />
    {#if !inline}<path class="mark" d="M14.5 15.5L24 33L33.5 15.5" pathLength="100" />{/if}
  </svg>
  {#if text}<span>{text}</span>{/if}
</span>

<style>
  .loading { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; padding: 20px; font-size: 13px; color: var(--vl-text-muted); text-align: center; }
  .loading.inline { display: inline-flex; flex-direction: row; gap: 8px; padding: 0; font: inherit; color: inherit; vertical-align: middle; }
  svg { width: 56px; height: 56px; flex: none; fill: none; stroke: var(--vl-accent); stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }
  .inline svg { width: 1.15em; height: 1.15em; stroke: currentColor; stroke-width: 6; overflow: visible; }
  .track { opacity: 0.18; }
  .ring { stroke-dasharray: 28 72; transform-origin: center; animation: turn 1.1s linear infinite; }
  .mark { stroke-width: 4.5; stroke-dasharray: 100; animation: draw 2.2s ease-in-out infinite; }
  @keyframes turn { to { transform: rotate(360deg); } }
  @keyframes draw {
    0% { stroke-dashoffset: 100; }
    45%, 60% { stroke-dashoffset: 0; }
    100% { stroke-dashoffset: -100; }
  }
  @media (prefers-reduced-motion: reduce) {
    .ring { animation-duration: 4s; }
    .mark { animation: none; stroke-dasharray: none; }
  }
</style>
