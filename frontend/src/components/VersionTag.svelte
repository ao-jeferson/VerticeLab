<script>
  // Versão e commit do painel, visíveis antes do login para saber qual build está aberto.
  import { onMount } from 'svelte';
  import { api } from '../lib/api.js';

  let text = '';
  onMount(async () => {
    const h = await api('/api/health').catch(() => null);
    if (h?.version) text = `VerticeLab v${h.version}${h.commit ? ` · ${h.commit}` : ''}`;
  });
</script>

{#if text}<p class="version-tag">{text}</p>{/if}

<style>
  .version-tag { margin: 14px 0 0; text-align: center; font-size: 12px; color: var(--vl-text-muted); }
</style>
