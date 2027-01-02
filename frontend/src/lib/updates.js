// Regras das telas de atualização dos apps. Os dados vêm de /api/app-updates.
import { formatWhen } from './versions.js';
import { formatSize } from './backup.js';

// Versão nova de um serviço, em uma linha: "1.2.0 → 1.3.0" ou "latest: imagem mais recente (1.3.0)".
export function changeText(service, target, tr) {
  if (service.tag !== target.tag) return `${service.tag} → ${target.tag}`;
  const latest = tr ? tr('ap.update.changeLatest').replace('{tag}', target.tag) : `${target.tag}: imagem mais recente`;
  return `${latest}${target.version ? ` (${target.version})` : ''}`;
}

// Serviços que o botão atualiza. Na mudança de versão principal, os outros serviços vão junto.
export function targets(services, major = false, tr) {
  if (major && !services.some((s) => s.major)) return [];
  return services
    .map((service) => ({ service, target: (major && service.major) || service.minor }))
    .filter((t) => t.target)
    .map(({ service, target }) => ({ name: service.service, text: changeText(service, target, tr), size: target.size }));
}

export const downloadText = (list, tr, locale = 'pt-BR') => {
  const total = list.reduce((sum, t) => sum + (t.size || 0), 0);
  if (!total) return '';
  return tr ? tr('ap.update.download').replace('{size}', formatSize(total, tr, locale)) : `Download de até ${formatSize(total)}.`;
};

// Resultado da última atualização: { tone, text }.
export function lastResult(last, tr, locale = 'pt-BR') {
  if (!last) return null;
  const when = formatWhen(last.at, undefined, false, locale);
  const change = last.change ? ` (${last.change})` : '';
  const fill = (key) => tr(key).replace('{when}', when).replace('{change}', change).replace('{message}', last.message ?? '');
  if (last.state === 'ok') return { tone: 'green', text: tr ? fill('ap.update.lastOk') : `Atualizado em ${when}${change}.` };
  if (last.state === 'refused') return { tone: 'amber', text: tr ? fill('ap.update.lastRefused') : `Não atualizado em ${when}: ${last.message}.` };
  if (last.state === 'reverted') return { tone: 'amber', text: tr ? fill('ap.update.lastReverted') : `Atualização de ${when}${change} desfeita: ${last.message}.` };
  return { tone: 'red', text: tr ? fill('ap.update.lastFailed') : `Atualização de ${when}${change} falhou: ${last.message}.` };
}

// Situação geral, para a etiqueta no topo da aba.
export function updateState(data, tr) {
  // labelKey (av.*, lote 4) segue junto do label (ap.*, lote 3): mesmo texto, chave de cada lote.
  if (data.available) return { tone: 'amber', labelKey: 'av.update.stateNew', label: tr ? tr('ap.update.newVersion') : 'Versão nova' };
  if (data.ignored) return { tone: 'green', labelKey: 'av.update.stateIgnored', label: tr ? tr('ap.update.stateIgnored') : 'Versão ignorada' };
  if (data.services.length && data.services.every((s) => s.error)) return { tone: 'amber', labelKey: 'av.update.stateUnverified', label: tr ? tr('ap.update.stateUnchecked') : 'Não verificado' };
  return { tone: 'green', labelKey: 'av.update.stateUpToDate', label: tr ? tr('ap.update.stateCurrent') : 'Em dia' };
}
