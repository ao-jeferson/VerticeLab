// Regras das telas de backup dos apps. Os dados vêm de /api/app-backups.
import { formatWhen } from './versions.js';

export const FREQUENCIES = [
  { id: 'off', label: 'Sem agenda', labelKey: 'ap.backup.freqOff' },
  { id: 'daily', label: 'Todo dia', labelKey: 'ap.backup.freqDaily' },
  { id: 'weekly', label: 'Todo domingo', labelKey: 'ap.backup.freqWeekly' },
];

const REASONS = {
  manual: 'Feito por você',
  agendado: 'Pela agenda',
  'antes de restaurar': 'Antes de restaurar',
  'antes de atualizar': 'Antes de atualizar',
};
const REASON_KEYS = {
  manual: 'ap.backup.reasonManual',
  agendado: 'ap.backup.reasonScheduled',
  'antes de restaurar': 'ap.backup.reasonBeforeRestore',
  'antes de atualizar': 'ap.backup.reasonBeforeUpdate',
};
// `tr` é o $t da conta; sem ele, o texto segue em português (telas de outros lotes).
export const reasonLabel = (snapshot, tr) => tr
  ? tr(REASON_KEYS[snapshot.tags?.motivo] ?? 'ap.backup.reasonDefault')
  : REASONS[snapshot.tags?.motivo] ?? 'Backup';

// Aceita (bytes, $t, locale) do lote detalhe e (bytes, locale, textoDesconhecido) do lote visao/operacao.
export function formatSize(bytes, trOrLocale, localeOrUnknown) {
  const tr = typeof trOrLocale === 'function' ? trOrLocale : null;
  const locale = tr ? localeOrUnknown ?? 'pt-BR' : trOrLocale ?? 'pt-BR';
  if (bytes == null) return tr ? tr('ap.backup.sizeUnknown') : localeOrUnknown ?? 'tamanho não calculado';
  for (const [unit, value] of [['TB', 1e12], ['GB', 1e9], ['MB', 1e6]]) {
    if (bytes >= value) return `${(bytes / value).toLocaleString(locale, { maximumFractionDigits: 1 })} ${unit}`;
  }
  return `${Math.max(bytes ? 1 : 0, Math.round(bytes / 1e3))} KB`;
}

// Situação do backup de um app em uma linha: { tone, label, detail }.
export function backupState({ last, last_ok: lastOk }, tr, locale = 'pt-BR') {
  const when = (iso) => formatWhen(iso, undefined, false, locale);
  if (!last) return { tone: 'amber', label: tr ? tr('ap.backup.stateNever') : 'Nunca feito', detail: tr ? tr('ap.backup.stateNeverDetail') : 'Os dados deste app não têm cópia.' };
  const kept = lastOk
    ? ` ${tr ? tr('ap.backup.lastGood').replace('{when}', when(lastOk.at)) : `Último bom: ${when(lastOk.at)}.`}`
    : ` ${tr ? tr('ap.backup.noGood') : 'Ainda não há um backup bom.'}`;
  if (last.state === 'failed') return { tone: 'red', label: tr ? tr('ap.backup.stateFailed') : 'Falhou', detail: `${when(last.at)}: ${last.message}.${kept}` };
  if (last.state === 'warning') return { tone: 'amber', label: tr ? tr('ap.backup.stateWarning') : 'Com aviso', detail: `${when(last.at)}: ${last.message}.` };
  return { tone: 'green', label: tr ? tr('ap.backup.stateDone') : 'Feito', detail: `${when(last.at)}, ${formatSize(last.size, tr, locale)}` };
}

// Resumo de todos os apps, para o Início. labels opcional traduz os textos
// (templates com {good}/{total}/{apps}/{when}); sem ele, português como antes.
export function backupSummary(apps = [], labels = {}) {
  const fill = (template, values) => Object.entries(values).reduce((s, [k, v]) => s.replace(`{${k}}`, v), template);
  const good = apps.filter((a) => a.last_ok);
  const failed = apps.filter((a) => a.last?.state === 'failed');
  const warned = apps.filter((a) => a.last?.state === 'warning');
  const newest = good.map((a) => a.last_ok.at).sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1);
  const title = good.length ? fill(labels.title ?? '{good} de {total} apps com backup', { good: good.length, total: apps.length }) : (labels.noApps ?? 'Nenhum app com backup');
  const text = failed.length ? fill(labels.failedIn ?? 'Falhou em {apps}', { apps: failed.map((a) => a.app).join(', ') })
    : warned.length ? fill(labels.warnedIn ?? 'Com aviso em {apps}', { apps: warned.map((a) => a.app).join(', ') })
    : newest ? fill(labels.newest ?? 'O mais recente é de {when}', { when: (labels.formatWhen ?? formatWhen)(newest) }) : (labels.noCopy ?? 'Os dados dos apps não têm cópia.');
  const tone = failed.length ? 'red' : good.length && good.length === apps.length && !warned.length ? 'green' : 'amber';
  return { title, text, tone, badge: { red: labels.badgeFailed ?? 'Falha', green: labels.badgeOk ?? 'Em dia', amber: labels.badgeIncomplete ?? 'Incompleto' }[tone] };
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
