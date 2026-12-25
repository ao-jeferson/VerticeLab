<script>
  import { Box } from 'lucide-svelte';

  export let slug = 'docker';
  export let size = 24;
  export let alt = '';

  let failed = false;
  // Outro ícone, nova tentativa: a falha era do anterior.
  $: slug, (failed = false);
  $: src = `https://cdn.jsdelivr.net/gh/selfhst/icons/svg/${slug}.svg`;
</script>

{#if !failed}
  <img
    {src}
    alt={alt || slug}
    width={size}
    height={size}
    loading="lazy"
    decoding="async"
    on:error={() => (failed = true)}
    style="object-fit: contain; display: block;"
  />
{:else}
  <Box {size} />
{/if}
