// Regras das telas de backup dos apps. Os dados vêm de /api/app-backups.
import { get } from 'svelte/store';
import { DEFAULT_LOCALE, DICT, locale } from './i18n.js';
import { formatWhen } from './versions.js';

// Texto no idioma da conta (chaves cfg.backup.*, lote Configurações); {nome} é substituído pelos valores.
const trCfg = (key, values = {}) => Object.entries(values).reduce(
  (out, [name, value]) => out.replaceAll(`{${name}}`, String(value)),
  DICT[get(locale)]?.[key] ?? DICT[DEFAULT_LOCALE][key] ?? key,
);

// labelKey: Configurações (cfg.*); apLabelKey: detalhe do app (ap.*). Mesmo texto, chave de cada lote.
export const FREQUENCIES = [
  { id: 'off', labelKey: 'cfg.backup.freq.off', apLabelKey: 'ap.backup.freqOff' },
  { id: 'daily', labelKey: 'cfg.backup.freq.daily', apLabelKey: 'ap.backup.freqDaily' },
  { id: 'weekly', labelKey: 'cfg.backup.freq.weekly', apLabelKey: 'ap.backup.freqWeekly' },
];

const REASON_KEYS_CFG = {
  manual: 'cfg.backup.reason.manual',
  agendado: 'cfg.backup.reason.scheduled',
  'antes de restaurar': 'cfg.backup.reason.beforeRestore',
  'antes de atualizar': 'cfg.backup.reason.beforeUpdate',
};
const REASON_KEYS_AP = {
  manual: 'ap.backup.reasonManual',
  agendado: 'ap.backup.reasonScheduled',
  'antes de restaurar': 'ap.backup.reasonBeforeRestore',
  'antes de atualizar': 'ap.backup.reasonBeforeUpdate',
};
// Com o $t do detalhe usa as chaves ap.*; sem ele, o idioma da conta pelas chaves cfg.*.
export const reasonLabel = (snapshot, tr) => (tr
  ? tr(REASON_KEYS_AP[snapshot.tags?.motivo] ?? 'ap.backup.reasonDefault')
  : trCfg(REASON_KEYS_CFG[snapshot.tags?.motivo] ?? 'cfg.backup.reason.fallback'));

// Aceita (bytes, $t, locale) do detalhe, (bytes, locale, textoDesconhecido) da Visão Geral
// e (bytes) de Configurações, que segue o idioma da conta.
export function formatSize(bytes, trOrLocale, localeOrUnknown) {
  const tr = typeof trOrLocale === 'function' ? trOrLocale : null;
  const loc = tr ? localeOrUnknown ?? get(locale) : trOrLocale ?? get(locale);
  if (bytes == null) {
    if (tr) return tr('ap.backup.sizeUnknown');
    return localeOrUnknown ?? trCfg('cfg.backup.sizeUnknown');
  }
  for (const [unit, value] of [['TB', 1e12], ['GB', 1e9], ['MB', 1e6]]) {
    if (bytes >= value) return `${(bytes / value).toLocaleString(loc, { maximumFractionDigits: 1 })} ${unit}`;
  }
  return `${Math.max(bytes ? 1 : 0, Math.round(bytes / 1e3))} KB`;
}

// Situação do backup de um app em uma linha: { tone, label, detail }.
// Com o $t do detalhe usa as chaves ap.*; sem ele, o idioma da conta pelas chaves cfg.*.
export function backupState({ last, last_ok: lastOk }, tr, loc = get(locale)) {
  const when = (iso) => formatWhen(iso, undefined, false, loc);
  const text = tr
    ? {
      never: tr('ap.backup.stateNever'), neverDetail: tr('ap.backup.stateNeverDetail'),
      lastGood: (w) => ` ${tr('ap.backup.lastGood').replace('{when}', w)}`,
      noGood: ` ${tr('ap.backup.noGood')}`, failed: tr('ap.backup.stateFailed'),
      warning: tr('ap.backup.stateWarning'), done: tr('ap.backup.stateDone'),
    }
    : {
      never: trCfg('cfg.backup.state.never'), neverDetail: trCfg('cfg.backup.state.neverDetail'),
      lastGood: (w) => trCfg('cfg.backup.state.lastGood', { when: w }),
      noGood: trCfg('cfg.backup.state.noGood'), failed: trCfg('cfg.backup.state.failed'),
      warning: trCfg('cfg.backup.state.warning'), done: trCfg('cfg.backup.state.done'),
    };
  if (!last) return { tone: 'amber', label: text.never, detail: text.neverDetail };
  const kept = lastOk ? text.lastGood(when(lastOk.at)) : text.noGood;
  if (last.state === 'failed') return { tone: 'red', label: text.failed, detail: `${when(last.at)}: ${last.message}.${kept}` };
  if (last.state === 'warning') return { tone: 'amber', label: text.warning, detail: `${when(last.at)}: ${last.message}.` };
  return { tone: 'green', label: text.done, detail: `${when(last.at)}, ${formatSize(last.size, tr ?? loc, tr ? loc : undefined)}` };
}

// Resumo de todos os apps, para o Início. labels opcional traduz os textos
// (templates com {good}/{total}/{apps}/{when}); sem ele, chaves cfg.backup.* no idioma da conta.
export function backupSummary(apps = [], labels = {}, localeCode) {
  // Inicio (lote 4) passa o tradutor $t + locale; Visao/Configuracoes passam rotulos ou nada.
  if (typeof labels === 'function') {
    const tr = labels;
    labels = {
      title: tr('cfg.backup.summary.count'), noApps: tr('cfg.backup.summary.none'),
      failedIn: tr('cfg.backup.summary.failedIn'), warnedIn: tr('cfg.backup.summary.warnedIn'),
      newest: tr('cfg.backup.summary.newest'), noCopy: tr('cfg.backup.summary.noCopy'),
      badgeFailed: tr('cfg.backup.summary.badgeRed'), badgeOk: tr('cfg.backup.summary.badgeGreen'),
      badgeIncomplete: tr('cfg.backup.summary.badgeAmber'),
      formatWhen: (iso) => formatWhen(iso, undefined, false, localeCode ?? get(locale)),
    };
  }
  const fill = (template, values) => Object.entries(values).reduce((s, [k, v]) => s.replace(`{${k}}`, v), template);
  const good = apps.filter((a) => a.last_ok);
  const failed = apps.filter((a) => a.last?.state === 'failed');
  const warned = apps.filter((a) => a.last?.state === 'warning');
  const newest = good.map((a) => a.last_ok.at).sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1);
  const title = good.length
    ? (labels.title ? fill(labels.title, { good: good.length, total: apps.length }) : trCfg('cfg.backup.summary.count', { good: good.length, total: apps.length }))
    : (labels.noApps ?? trCfg('cfg.backup.summary.none'));
  const text = failed.length ? (labels.failedIn ? fill(labels.failedIn, { apps: failed.map((a) => a.app).join(', ') }) : trCfg('cfg.backup.summary.failedIn', { apps: failed.map((a) => a.app).join(', ') }))
    : warned.length ? (labels.warnedIn ? fill(labels.warnedIn, { apps: warned.map((a) => a.app).join(', ') }) : trCfg('cfg.backup.summary.warnedIn', { apps: warned.map((a) => a.app).join(', ') }))
    : newest ? (labels.newest ? fill(labels.newest, { when: (labels.formatWhen ?? formatWhen)(newest) }) : trCfg('cfg.backup.summary.newest', { when: formatWhen(newest, undefined, false, get(locale)) }))
    : (labels.noCopy ?? trCfg('cfg.backup.summary.noCopy'));
  const tone = failed.length ? 'red' : good.length && good.length === apps.length && !warned.length ? 'green' : 'amber';
  return { title, text, tone, badge: { red: labels.badgeFailed ?? trCfg('cfg.backup.summary.badgeRed'), green: labels.badgeOk ?? trCfg('cfg.backup.summary.badgeGreen'), amber: labels.badgeIncomplete ?? trCfg('cfg.backup.summary.badgeAmber') }[tone] };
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
