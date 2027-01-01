<script>
  // Marca do VerticeLab: V ciano (dados) + roma (acao), no no vertice.
  // A mesma forma esta em public/favicon.svg e docs/brand/.
  export let size = 24;
</script>

<svg width={size} height={size} viewBox="0 0 120 120" aria-hidden="true">
  <rect width="120" height="120" rx="16" fill="#071827" />
  <path d="M30 32 L60 88" stroke="#38D6E8" stroke-width="14" fill="none" />
  <path d="M60 88 L90 32" stroke="#E5484D" stroke-width="14" fill="none" />
  <circle cx="30" cy="32" r="6" fill="#38D6E8" stroke="#071827" stroke-width="3" />
  <circle cx="90" cy="32" r="6" fill="#E5484D" stroke="#071827" stroke-width="3" />
  <circle cx="60" cy="88" r="8" fill="#F2F7FB" stroke="#071827" stroke-width="3" />
</svg>

<style>
  svg { display: block; flex: none; }
</style>
