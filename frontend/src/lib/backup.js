// Regras das telas de backup dos apps. Os dados vêm de /api/app-backups.
import { formatWhen } from './versions.js';
import { DICT } from './i18n.js';
const pt = (key) => DICT['pt-BR'][key] ?? key;

export const FREQUENCIES = [
  { id: 'off', label: 'Sem agenda' },
  { id: 'daily', label: 'Todo dia' },
  { id: 'weekly', label: 'Todo domingo' },
];

const REASONS = {
  manual: 'Feito por você',
  agendado: 'Pela agenda',
  'antes de restaurar': 'Antes de restaurar',
  'antes de atualizar': 'Antes de atualizar',
};
export const reasonLabel = (snapshot) => REASONS[snapshot.tags?.motivo] ?? 'Backup';

// Aceita (bytes, tr, locale) do lote Apps/Loja/Início e (bytes, locale, unknown)
// do lote Visão/Operação; sem nada, português como antes.
export function formatSize(bytes, trOrLocale = pt, localeOrUnknown = 'pt-BR') {
  const localeCode = typeof trOrLocale === 'function' ? localeOrUnknown : trOrLocale;
  if (bytes == null) return typeof trOrLocale === 'function' ? trOrLocale('av.backup.sizeUnknown') : (localeOrUnknown === 'pt-BR' ? 'tamanho não calculado' : localeOrUnknown);
  for (const [unit, value] of [['TB', 1e12], ['GB', 1e9], ['MB', 1e6]]) {
    if (bytes >= value) return `${(bytes / value).toLocaleString(localeCode, { maximumFractionDigits: 1 })} ${unit}`;
  }
  return `${Math.max(bytes ? 1 : 0, Math.round(bytes / 1e3))} KB`;
}

// Situação do backup de um app em uma linha: { tone, label, detail }.
export function backupState({ last, last_ok: lastOk }, tr = pt, localeCode = 'pt-BR') {
  const when = (iso) => formatWhen(iso, undefined, false, localeCode);
  if (!last) return { tone: 'amber', label: tr('av.backup.never'), detail: tr('av.backup.neverDetail') };
  const kept = lastOk ? tr('av.backup.lastGood').replace('{when}', when(lastOk.at)) : tr('av.backup.noGoodYet');
  if (last.state === 'failed') return { tone: 'red', label: tr('av.backup.failed'), detail: `${when(last.at)}: ${last.message}.${kept}` };
  if (last.state === 'warning') return { tone: 'amber', label: tr('av.backup.warning'), detail: `${when(last.at)}: ${last.message}.` };
  return { tone: 'green', label: tr('av.backup.done'), detail: `${when(last.at)}, ${formatSize(last.size, tr, localeCode)}` };
}

// Resumo de todos os apps, para o Início. Aceita o tradutor $t + locale
// (lote Apps/Loja/Início) ou um objeto de templates prontos (lote Visão/Operação).
export function backupSummary(apps = [], trOrLabels = pt, localeCode = 'pt-BR') {
  const tr = typeof trOrLabels === 'function' ? trOrLabels : null;
  const labels = tr ? {} : trOrLabels;
  const fill = (template, values) => Object.entries(values).reduce((s, [k, v]) => s.replace(`{${k}}`, v), template);
  const good = apps.filter((a) => a.last_ok);
  const failed = apps.filter((a) => a.last?.state === 'failed');
  const warned = apps.filter((a) => a.last?.state === 'warning');
  const newest = good.map((a) => a.last_ok.at).sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1);
  const title = good.length
    ? (tr ? tr('av.backup.summaryCount').replace('{good}', good.length).replace('{total}', apps.length)
      : fill(labels.title ?? '{good} de {total} apps com backup', { good: good.length, total: apps.length }))
    : (tr ? tr('av.backup.summaryNone') : (labels.noApps ?? 'Nenhum app com backup'));
  const text = failed.length
    ? (tr ? tr('av.backup.summaryFailed').replace('{apps}', failed.map((a) => a.app).join(', '))
      : fill(labels.failedIn ?? 'Falhou em {apps}', { apps: failed.map((a) => a.app).join(', ') }))
    : warned.length
      ? (tr ? tr('av.backup.summaryWarned').replace('{apps}', warned.map((a) => a.app).join(', '))
        : fill(labels.warnedIn ?? 'Com aviso em {apps}', { apps: warned.map((a) => a.app).join(', ') }))
      : newest
        ? (tr ? tr('av.backup.summaryNewest').replace('{when}', formatWhen(newest, undefined, false, localeCode))
          : fill(labels.newest ?? 'O mais recente é de {when}', { when: (labels.formatWhen ?? formatWhen)(newest) }))
        : (tr ? tr('av.backup.summaryNoCopy') : (labels.noCopy ?? 'Os dados dos apps não têm cópia.'));
  const tone = failed.length ? 'red' : good.length && good.length === apps.length && !warned.length ? 'green' : 'amber';
  const badge = tr
    ? { red: tr('av.backup.badgeFailed'), green: tr('av.backup.badgeOk'), amber: tr('av.backup.badgeIncomplete') }[tone]
    : { red: labels.badgeFailed ?? 'Falha', green: labels.badgeOk ?? 'Em dia', amber: labels.badgeIncomplete ?? 'Incompleto' }[tone];
  return { title, text, tone, badge };
}

// Outros apps que param junto, por gravarem nas mesmas pastas.
export const othersPaused = (detail) => detail.pauses.filter((a) => a !== detail.app);

// O backup é de outra versão do app: mudou o compose no Git ou, com uma tag como latest, a imagem.
export function isOtherVersion(info, { version, images = {} }) {
  if (!info.version || !version) return false;
  const saved = Object.entries(info.images ?? {});
  return info.version !== version
    || saved.some(([name, ref]) => ref.includes('@') && images[name]?.includes('@') && ref !== images[name]);
}
