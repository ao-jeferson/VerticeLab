<script>
  // Mínimo, média e pico de uma série, em uma linha.
  export let items; // [[rótulo, valor], …]
</script>

<dl>{#each items as [label, value]}<div><dt>{label}</dt><dd>{value}</dd></div>{/each}</dl>

<style>
  dl { display: flex; flex-wrap: wrap; gap: 8px 22px; margin: 0; }
  dt { font-size: 11.5px; color: var(--vl-text-muted); }
  dd { margin: 1px 0 0; font-size: 16px; font-weight: 600; }
</style>
