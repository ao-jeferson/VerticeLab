<script>
  import { fallbackInitial, iconPlate } from '../../lib/icon-plate.js';
  import { resolvedTheme } from '../store.js';

  export let slug = 'docker';
  export let url = ''; // ícone do catálogo; sem ele, ou se falhar, vale o do selfh.st
  export let size = 24;
  export let alt = '';
  export let name = ''; // nome humano para a inicial quando o ícone falta

  const SAMPLE = 32;
  // Alguns apps só têm PNG no selfh.st.
  $: sources = [url, ...['svg', 'png'].map((kind) => `https://cdn.jsdelivr.net/gh/selfhst/icons/${kind}/${slug}.${kind}`)].filter(Boolean);
  let attempt = 0;
  // Outro ícone, nova tentativa: a falha e a medida eram do anterior.
  let pixels = null;
  // Imagem que o navegador não deixa medir (origem sem CORS): sem medida, usa base clara.
  let unreadable = false;
  $: reset(url, slug);
  $: src = sources[attempt];
  // O ícone fica sobre o painel e sobre a caixa dele (o fundo de cartão, mais claro ou escuro).
  // Recalcula quando o tema ou o fundo muda.
  $: backgrounds = [...$resolvedTheme.backgrounds.panels, ...$resolvedTheme.backgrounds.hovers];
  $: plate = pixels ? iconPlate(pixels, backgrounds) : unreadable ? '#ffffff' : '';
  $: fallback = fallbackInitial(name || alt, slug);

  function reset() {
    attempt = 0;
    pixels = null;
    unreadable = false;
  }

  function measure(event) {
    try {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = SAMPLE;
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      ctx.drawImage(event.currentTarget, 0, 0, SAMPLE, SAMPLE);
      pixels = ctx.getImageData(0, 0, SAMPLE, SAMPLE).data;
    } catch {
      // Navegador que não deixa ler os pixels: o ícone ganha base clara, que deixa traço escuro visível.
      pixels = null;
      unreadable = true;
    }
  }
</script>

{#if src}
  <img
    {src}
    alt={alt || slug}
    width={size}
    height={size}
    loading="lazy"
    decoding="async"
    crossorigin="anonymous"
    on:load={measure}
    on:error={() => (attempt += 1)}
    style="object-fit: contain; display: block; box-sizing: border-box; flex-shrink: 0;{plate ? ` background: ${plate}; padding: ${Math.round(size / 9)}px; border-radius: ${Math.round(size / 5)}px;` : ''}"
  />
{:else}
  <span class="icon-fallback" aria-hidden="true"
    style="width: {size}px; height: {size}px; font-size: {Math.max(11, Math.round(size * 0.52))}px; background: hsl({fallback.hue} 55% 38%);">{fallback.letter}</span>
{/if}

<style>
  .icon-fallback {
    display: grid; place-items: center; flex-shrink: 0; box-sizing: border-box;
    border-radius: 22%; color: #fff; font-weight: 700; line-height: 1; user-select: none;
  }
</style>
