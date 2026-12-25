// Envio de papel de parede. A imagem é reduzida no navegador: chega leve ao painel e sem os
// metadados da foto, como o local em que foi tirada.
import { api } from './api.js';

const MAX_SIDE = 2560;
const MAX_INPUT = 40 * 1024 * 1024;
export const UPLOAD_PREFIX = 'upload:';

/** Medidas finais, sem ampliar imagem pequena. */
export function fitSize(width, height, max = MAX_SIDE) {
  const scale = Math.min(1, max / Math.max(width, height));
  return [Math.max(1, Math.round(width * scale)), Math.max(1, Math.round(height * scale))];
}

export const uploadUrl = (wallpaperId) =>
  wallpaperId.startsWith(UPLOAD_PREFIX) ? `/api/wallpapers/${wallpaperId.slice(UPLOAD_PREFIX.length)}` : null;

async function shrink(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    try {
      await img.decode();
    } catch {
      throw new Error('O navegador não conseguiu abrir este arquivo. Use uma imagem JPG, PNG ou WebP.');
    }
    const canvas = document.createElement('canvas');
    [canvas.width, canvas.height] = fitSize(img.naturalWidth, img.naturalHeight);
    const ctx = canvas.getContext('2d');
    // JPEG não tem transparência: sem isto, a área transparente vira preto puro.
    ctx.fillStyle = '#181b22';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.86));
    if (!blob) throw new Error('Não foi possível preparar a imagem.');
    return blob;
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function uploadWallpaper(file) {
  if (file.size > MAX_INPUT) throw new Error('Arquivo maior que 40 MB. Escolha uma imagem menor.');
  const blob = await shrink(file);
  const name = file.name.replace(/\.[^.]+$/, '').slice(0, 60);
  const r = await fetch(`/api/wallpapers?name=${encodeURIComponent(name)}`, {
    method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': blob.type }, body: blob,
  });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Falha no envio (HTTP ${r.status}).`);
  return body;
}

export const listWallpapers = () => api('/api/wallpapers');

export async function deleteWallpaper(id) {
  const r = await fetch(`/api/wallpapers/${id}`, { method: 'DELETE', credentials: 'same-origin' });
  // 404: já não existe, por exemplo removida em outra aba.
  if (!r.ok && r.status !== 404) throw new Error(`Não foi possível remover a imagem (HTTP ${r.status}).`);
}
