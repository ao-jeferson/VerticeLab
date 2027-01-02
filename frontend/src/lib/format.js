// Tamanho em unidades de 1024, no idioma da conta (ou no locale passado): 1572864 vira "1,5 MB" em pt-BR.
import { currentLocale } from './i18n.js';
export function formatBytes(bytes, locale = currentLocale()) {
  if (bytes == null) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0;
  let value = bytes;
  while (value >= 1024 && i < units.length - 1) { value /= 1024; i++; }
  return `${value.toLocaleString(locale, { maximumFractionDigits: i && value < 100 ? 1 : 0 })} ${units[i]}`;
}

// Tira cores e movimentos de cursor que alguns programas escrevem no log.
export const stripAnsi = (text) => text.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)/g, '').replace(/\r(?=\n)/g, '');
