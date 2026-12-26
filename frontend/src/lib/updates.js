// Regras das telas de atualização dos apps. Os dados vêm de /api/app-updates.
import { formatWhen } from './versions.js';
import { formatSize } from './backup.js';

// Versão nova de um serviço, em uma linha: "1.2.0 → 1.3.0" ou "latest: imagem mais recente (1.3.0)".
export function changeText(service, target) {
  if (service.tag !== target.tag) return `${service.tag} → ${target.tag}`;
  return `${target.tag}: imagem mais recente${target.version ? ` (${target.version})` : ''}`;
}

// Serviços que o botão atualiza. Na mudança de versão principal, os outros serviços vão junto.
export function targets(services, major = false) {
  if (major && !services.some((s) => s.major)) return [];
  return services
    .map((service) => ({ service, target: (major && service.major) || service.minor }))
    .filter((t) => t.target)
    .map(({ service, target }) => ({ name: service.service, text: changeText(service, target), size: target.size }));
}

export const downloadText = (list) => {
  const total = list.reduce((sum, t) => sum + (t.size || 0), 0);
  return total ? `Download de até ${formatSize(total)}.` : '';
};

// Resultado da última atualização: { tone, text }.
export function lastResult(last) {
  if (!last) return null;
  const when = formatWhen(last.at);
  const change = last.change ? ` (${last.change})` : '';
  if (last.state === 'ok') return { tone: 'green', text: `Atualizado em ${when}${change}.` };
  if (last.state === 'refused') return { tone: 'amber', text: `Não atualizado em ${when}: ${last.message}.` };
  if (last.state === 'reverted') return { tone: 'amber', text: `Atualização de ${when}${change} desfeita: ${last.message}.` };
  return { tone: 'red', text: `Atualização de ${when}${change} falhou: ${last.message}.` };
}

// Situação geral, para a etiqueta no topo da aba.
export function updateState(data) {
  if (data.available) return { tone: 'amber', label: 'Versão nova' };
  if (data.ignored) return { tone: 'green', label: 'Versão ignorada' };
  if (data.services.length && data.services.every((s) => s.error)) return { tone: 'amber', label: 'Não verificado' };
  return { tone: 'green', label: 'Em dia' };
}
