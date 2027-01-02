// Regras das telas de backup dos apps. Os dados vêm de /api/app-backups.
import { get } from 'svelte/store';
import { DICT, locale } from './i18n.js';
import { formatWhen } from './versions.js';

// Texto no idioma da conta (chaves cfg.backup.*); {nome} é substituído pelos valores.
const tr = (key, values = {}) => Object.entries(values).reduce(
  (out, [name, value]) => out.replaceAll(`{${name}}`, String(value)),
  DICT[get(locale)]?.[key] ?? DICT['pt-BR'][key] ?? key,
);

export const FREQUENCIES = [
  { id: 'off', labelKey: 'cfg.backup.freq.off' },
  { id: 'daily', labelKey: 'cfg.backup.freq.daily' },
  { id: 'weekly', labelKey: 'cfg.backup.freq.weekly' },
];

const REASON_KEYS = {
  manual: 'cfg.backup.reason.manual',
  agendado: 'cfg.backup.reason.scheduled',
  'antes de restaurar': 'cfg.backup.reason.beforeRestore',
  'antes de atualizar': 'cfg.backup.reason.beforeUpdate',
};
export const reasonLabel = (snapshot) => tr(REASON_KEYS[snapshot.tags?.motivo] ?? 'cfg.backup.reason.fallback');

export function formatSize(bytes, loc, unknown) {
  if (bytes == null) return unknown ?? tr('cfg.backup.sizeUnknown');
  for (const [unit, value] of [['TB', 1e12], ['GB', 1e9], ['MB', 1e6]]) {
    if (bytes >= value) return `${(bytes / value).toLocaleString(loc ?? get(locale), { maximumFractionDigits: 1 })} ${unit}`;
  }
  return `${Math.max(bytes ? 1 : 0, Math.round(bytes / 1e3))} KB`;
}

// Situação do backup de um app em uma linha: { tone, label, detail }.
export function backupState({ last, last_ok: lastOk }) {
  const loc = get(locale);
  if (!last) return { tone: 'amber', label: tr('cfg.backup.state.never'), detail: tr('cfg.backup.state.neverDetail') };
  const kept = lastOk ? tr('cfg.backup.state.lastGood', { when: formatWhen(lastOk.at, undefined, false, loc) }) : tr('cfg.backup.state.noGood');
  if (last.state === 'failed') return { tone: 'red', label: tr('cfg.backup.state.failed'), detail: `${formatWhen(last.at, undefined, false, loc)}: ${last.message}.${kept}` };
  if (last.state === 'warning') return { tone: 'amber', label: tr('cfg.backup.state.warning'), detail: `${formatWhen(last.at, undefined, false, loc)}: ${last.message}.` };
  return { tone: 'green', label: tr('cfg.backup.state.done'), detail: `${formatWhen(last.at, undefined, false, loc)}, ${formatSize(last.size)}` };
}

// Resumo de todos os apps, para o Início. labels opcional traduz os textos
// (templates com {good}/{total}/{apps}/{when}); sem ele, chaves cfg.backup.* no idioma da conta.
export function backupSummary(apps = [], labels = {}) {
  const fill = (template, values) => Object.entries(values).reduce((s, [k, v]) => s.replace(`{${k}}`, v), template);
  const good = apps.filter((a) => a.last_ok);
  const failed = apps.filter((a) => a.last?.state === 'failed');
  const warned = apps.filter((a) => a.last?.state === 'warning');
  const newest = good.map((a) => a.last_ok.at).sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1);
  const title = good.length
    ? (labels.title ? fill(labels.title, { good: good.length, total: apps.length }) : tr('cfg.backup.summary.count', { good: good.length, total: apps.length }))
    : (labels.noApps ?? tr('cfg.backup.summary.none'));
  const text = failed.length ? (labels.failedIn ? fill(labels.failedIn, { apps: failed.map((a) => a.app).join(', ') }) : tr('cfg.backup.summary.failedIn', { apps: failed.map((a) => a.app).join(', ') }))
    : warned.length ? (labels.warnedIn ? fill(labels.warnedIn, { apps: warned.map((a) => a.app).join(', ') }) : tr('cfg.backup.summary.warnedIn', { apps: warned.map((a) => a.app).join(', ') }))
    : newest ? (labels.newest ? fill(labels.newest, { when: (labels.formatWhen ?? formatWhen)(newest) }) : tr('cfg.backup.summary.newest', { when: formatWhen(newest, undefined, false, get(locale)) }))
    : (labels.noCopy ?? tr('cfg.backup.summary.noCopy'));
  const tone = failed.length ? 'red' : good.length && good.length === apps.length && !warned.length ? 'green' : 'amber';
  return { title, text, tone, badge: { red: labels.badgeFailed ?? tr('cfg.backup.summary.badgeRed'), green: labels.badgeOk ?? tr('cfg.backup.summary.badgeGreen'), amber: labels.badgeIncomplete ?? tr('cfg.backup.summary.badgeAmber') }[tone] };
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
