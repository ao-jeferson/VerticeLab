// Regras das telas de atualização dos apps. Os dados vêm de /api/app-updates.
import { formatWhen } from './versions.js';
import { formatSize } from './backup.js';
import { DICT } from './i18n.js';
const pt = (key) => DICT['pt-BR'][key] ?? key;

// Versão nova de um serviço, em uma linha: "1.2.0 → 1.3.0" ou "latest: imagem mais recente (1.3.0)".
export function changeText(service, target, tr = pt) {
  if (service.tag !== target.tag) return `${service.tag} → ${target.tag}`;
  return `${tr('av.update.latestImage').replace('{tag}', target.tag)}${target.version ? ` (${target.version})` : ''}`;
}

// Serviços que o botão atualiza. Na mudança de versão principal, os outros serviços vão junto.
export function targets(services, major = false, tr = pt) {
  if (major && !services.some((s) => s.major)) return [];
  return services
    .map((service) => ({ service, target: (major && service.major) || service.minor }))
    .filter((t) => t.target)
    .map(({ service, target }) => ({ name: service.service, text: changeText(service, target, tr), size: target.size }));
}

export const downloadText = (list, tr = pt, localeCode = 'pt-BR') => {
  const total = list.reduce((sum, t) => sum + (t.size || 0), 0);
  return total ? tr('av.update.download').replace('{size}', formatSize(total, tr, localeCode)) : '';
};

// Resultado da última atualização: { tone, text }.
export function lastResult(last, tr = pt, localeCode = 'pt-BR') {
  if (!last) return null;
  const when = formatWhen(last.at, undefined, false, localeCode);
  const change = last.change ? ` (${last.change})` : '';
  const fill = (key) => tr(key).replace('{when}', when).replace('{change}', change).replace('{message}', last.message ?? '');
  if (last.state === 'ok') return { tone: 'green', text: fill('av.update.lastOk') };
  if (last.state === 'refused') return { tone: 'amber', text: fill('av.update.lastRefused') };
  if (last.state === 'reverted') return { tone: 'amber', text: fill('av.update.lastReverted') };
  return { tone: 'red', text: fill('av.update.lastFailed') };
}

// Situação geral, para a etiqueta no topo da aba.
export function updateState(data) {
  if (data.available) return { tone: 'amber', labelKey: 'av.update.stateNew' };
  if (data.ignored) return { tone: 'green', labelKey: 'av.update.stateIgnored' };
  if (data.services.length && data.services.every((s) => s.error)) return { tone: 'amber', labelKey: 'av.update.stateUnverified' };
  return { tone: 'green', labelKey: 'av.update.stateUpToDate' };
}
