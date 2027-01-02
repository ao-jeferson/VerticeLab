// Regras das telas de backup dos apps. Os dados vêm de /api/app-backups.
import { formatWhen } from './versions.js';
import { tr, currentLocale } from './i18n.js';

export const FREQUENCIES = [
  { id: 'off', labelKey: 'bk.freqOff' },
  { id: 'daily', labelKey: 'bk.freqDaily' },
  { id: 'weekly', labelKey: 'bk.freqWeekly' },
];

const REASONS = {
  manual: 'bk.reasonManual',
  agendado: 'bk.reasonScheduled',
  'antes de restaurar': 'bk.reasonBeforeRestore',
  'antes de atualizar': 'bk.reasonBeforeUpdate',
};
export const reasonLabel = (snapshot) => (REASONS[snapshot.tags?.motivo] ? tr(REASONS[snapshot.tags.motivo]) : 'Backup');

export function formatSize(bytes) {
  if (bytes == null) return tr('bk.sizeUnknown');
  for (const [unit, value] of [['TB', 1e12], ['GB', 1e9], ['MB', 1e6]]) {
    if (bytes >= value) return `${(bytes / value).toLocaleString(currentLocale(), { maximumFractionDigits: 1 })} ${unit}`;
  }
  return `${Math.max(bytes ? 1 : 0, Math.round(bytes / 1e3))} KB`;
}

// Situação do backup de um app em uma linha: { tone, label, detail }.
export function backupState({ last, last_ok: lastOk }) {
  if (!last) return { tone: 'amber', label: tr('bk.never'), detail: tr('bk.noCopy') };
  const kept = lastOk ? tr('bk.lastGood', { when: formatWhen(lastOk.at, undefined, false, currentLocale()) }) : tr('bk.noGoodYet');
  if (last.state === 'failed') return { tone: 'red', label: tr('bk.failed'), detail: `${formatWhen(last.at, undefined, false, currentLocale())}: ${last.message}.${kept}` };
  if (last.state === 'warning') return { tone: 'amber', label: tr('bk.withWarning'), detail: `${formatWhen(last.at, undefined, false, currentLocale())}: ${last.message}.` };
  return { tone: 'green', label: tr('bk.done'), detail: `${formatWhen(last.at, undefined, false, currentLocale())}, ${formatSize(last.size)}` };
}

// Resumo de todos os apps, para o Início.
export function backupSummary(apps = []) {
  const good = apps.filter((a) => a.last_ok);
  const failed = apps.filter((a) => a.last?.state === 'failed');
  const warned = apps.filter((a) => a.last?.state === 'warning');
  const newest = good.map((a) => a.last_ok.at).sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1);
  const title = good.length ? tr('bk.summaryTitle', { good: good.length, total: apps.length }) : tr('bk.summaryNone');
  const text = failed.length ? tr('bk.summaryFailed', { apps: failed.map((a) => a.app).join(', ') })
    : warned.length ? tr('bk.summaryWarned', { apps: warned.map((a) => a.app).join(', ') })
    : newest ? tr('bk.summaryNewest', { when: formatWhen(newest, undefined, false, currentLocale()) }) : tr('bk.summaryNoCopy');
  const tone = failed.length ? 'red' : good.length && good.length === apps.length && !warned.length ? 'green' : 'amber';
  return { title, text, tone, badge: tr({ red: 'bk.badgeFailed', green: 'bk.badgeOk', amber: 'bk.badgeIncomplete' }[tone]) };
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
