// Mede o ponto mais claro e o mais escuro de uma imagem, para o contraste usar o fundo real.
const SIZE = 48;
const cache = new Map();

/** Extremos de luminância dos pixels, ignorando 0,2% de cada ponta (reflexos isolados). */
export function extremesOf(data) {
  const pixels = [];
  for (let i = 0; i < data.length; i += 4) pixels.push([data[i], data[i + 1], data[i + 2]]);
  const light = ([r, g, b]) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
  pixels.sort((a, b) => light(b) - light(a));
  const cut = Math.floor(pixels.length / 500);
  return [pixels[cut], pixels[pixels.length - 1 - cut]];
}

/** Devolve [mais claro, mais escuro], ou null se a imagem não puder ser lida. */
export function measureWallpaper(url) {
  if (!cache.has(url)) {
    cache.set(url, new Promise((resolve) => {
      const fail = () => { cache.delete(url); resolve(null); };
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.onload = () => {
        try {
          const canvas = document.createElement('canvas');
          canvas.width = canvas.height = SIZE;
          const ctx = canvas.getContext('2d');
          ctx.drawImage(img, 0, 0, SIZE, SIZE);
          resolve(extremesOf(ctx.getImageData(0, 0, SIZE, SIZE).data));
        } catch { fail(); }
      };
      img.onerror = fail;
      img.src = url;
    }));
  }
  return cache.get(url);
}
